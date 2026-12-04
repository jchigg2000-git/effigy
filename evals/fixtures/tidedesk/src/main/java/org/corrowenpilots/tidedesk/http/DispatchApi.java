package org.corrowenpilots.tidedesk.http;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import java.util.concurrent.Executors;
import java.util.logging.Level;
import java.util.logging.Logger;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

import org.corrowenpilots.tidedesk.dispatch.DispatchService;
import org.corrowenpilots.tidedesk.dispatch.DispatchService.DispatchException;
import org.corrowenpilots.tidedesk.dispatch.DispatchService.MovementRequest;
import org.corrowenpilots.tidedesk.store.DispatchRepository;

/**
 * JSON-over-HTTP front end for the dispatch desk, built on the JDK's own HTTP server.
 *
 * <pre>
 * GET /health, GET /pilots, GET /movements, POST /movements (plan)
 * GET|DELETE /movements/{id}             read, cancel
 * GET  /movements/{id}/pilots            eligible pilots in rotation order
 * POST /movements/{id}/assignment        body {"pilotId":"P-104"}
 * </pre>
 */
public final class DispatchApi {

    private static final Logger LOG = Logger.getLogger(DispatchApi.class.getName());
    private static final int MAX_BODY_BYTES = 64 * 1024;
    private static final Pattern MOVEMENT_PATH =
            Pattern.compile("^/movements/(MV-\\d{6})(?:/(pilots|assignment))?$");

    record AssignmentRequest(String pilotId) { }

    private final HttpServer server;
    private final DispatchService service;
    private final DispatchRepository repository;
    private final ObjectMapper json = new ObjectMapper()
            .registerModule(new JavaTimeModule())
            .disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS)
            .enable(DeserializationFeature.FAIL_ON_NULL_FOR_PRIMITIVES);

    public DispatchApi(int port, DispatchService service, DispatchRepository repository) throws IOException {
        this.service = service;
        this.repository = repository;
        this.server = HttpServer.create(new InetSocketAddress(port), 0);
        this.server.createContext("/", this::handle);
        this.server.setExecutor(Executors.newFixedThreadPool(4));
    }

    public void start() {
        server.start();
        LOG.info("Dispatch API listening on port " + server.getAddress().getPort());
    }

    public void stop() {
        server.stop(2);
    }

    private void handle(HttpExchange exchange) throws IOException {
        try {
            route(exchange);
        } catch (DispatchException e) {
            send(exchange, statusFor(e.reason()), Map.of("error", e.reason().name(), "message", e.getMessage()));
        } catch (JsonProcessingException e) {
            send(exchange, 400, Map.of("error", "BAD_JSON", "message", String.valueOf(e.getOriginalMessage())));
        } catch (RuntimeException e) {
            LOG.log(Level.SEVERE, "Unhandled error on " + exchange.getRequestMethod() + " " + exchange.getRequestURI(), e);
            send(exchange, 500, Map.of("error", "INTERNAL", "message", "unexpected failure"));
        } finally {
            exchange.close();
        }
    }

    private void route(HttpExchange ex) throws IOException {
        String path = ex.getRequestURI().getPath();
        Matcher movement = MOVEMENT_PATH.matcher(path);
        switch (path) {
            case "/health" -> { if (allow(ex, "GET")) send(ex, 200, Map.of("status", "UP")); }
            case "/pilots" -> { if (allow(ex, "GET")) send(ex, 200, repository.listPilots()); }
            case "/movements" -> {
                if (!allow(ex, "GET", "POST")) return;
                if (ex.getRequestMethod().equals("GET")) {
                    send(ex, 200, repository.listMovements());
                } else {
                    var created = service.plan(readBody(ex, MovementRequest.class));
                    ex.getResponseHeaders().add("Location", "/movements/" + created.id());
                    send(ex, 201, created);
                }
            }
            default -> {
                if (!movement.matches()) {
                    send(ex, 404, Map.of("error", "NOT_FOUND", "message", "no such resource"));
                    return;
                }
                routeMovement(ex, movement.group(1), movement.group(2));
            }
        }
    }

    private void routeMovement(HttpExchange ex, String id, String sub) throws IOException {
        if (sub == null) {
            if (!allow(ex, "GET", "DELETE")) return;
            send(ex, 200, ex.getRequestMethod().equals("GET") ? service.get(id) : service.cancel(id));
        } else if (sub.equals("pilots")) {
            if (allow(ex, "GET")) send(ex, 200, service.eligiblePilots(id));
        } else if (allow(ex, "POST")) {
            AssignmentRequest body = readBody(ex, AssignmentRequest.class);
            send(ex, 200, service.assign(id, String.valueOf(body.pilotId())));
        }
    }

    /** Answers 405 with an Allow header and returns false when the method is not permitted. */
    private boolean allow(HttpExchange ex, String... methods) throws IOException {
        if (List.of(methods).contains(ex.getRequestMethod())) {
            return true;
        }
        ex.getResponseHeaders().add("Allow", String.join(", ", methods));
        send(ex, 405, Map.of("error", "METHOD_NOT_ALLOWED", "message", ex.getRequestMethod() + " not supported here"));
        return false;
    }

    private <T> T readBody(HttpExchange ex, Class<T> type) throws IOException {
        byte[] body = ex.getRequestBody().readNBytes(MAX_BODY_BYTES + 1);
        if (body.length > MAX_BODY_BYTES) {
            throw new DispatchException(DispatchService.Reason.INVALID, "request body exceeds " + MAX_BODY_BYTES + " bytes");
        }
        return json.readValue(body, type);
    }

    private void send(HttpExchange ex, int status, Object payload) throws IOException {
        byte[] bytes = json.writeValueAsString(payload).getBytes(StandardCharsets.UTF_8);
        ex.getResponseHeaders().set("Content-Type", "application/json; charset=utf-8");
        ex.sendResponseHeaders(status, bytes.length);
        ex.getResponseBody().write(bytes);
    }

    static int statusFor(DispatchService.Reason reason) {
        return switch (reason) {
            case NOT_FOUND -> 404;
            case INVALID -> 400;
            case BERTH, LICENCE, TIDE -> 422;
            case REST, STATE -> 409;
        };
    }
}
