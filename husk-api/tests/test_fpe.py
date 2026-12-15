import shutil
import subprocess
import sys
import time
from unittest.mock import patch

import pytest

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def _post(body: dict):
    r = client.post("/husk/fpe", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_fpe_registered():
    r = client.get("/solutions")
    slugs = [s["slug"] for s in r.json()["solutions"]]
    assert "fpe" in slugs


def test_fpe_preserves_length():
    src = "def get_customer_email(customer_id):\n    return customer_id"
    out = _post({"input": src, "crumb_level": 1})["output"]
    assert len(out) == len(src)


def test_fpe_deterministic():
    src = "function processOrder(order) { return order.total; }"
    a = _post({"input": src, "crumb_level": 1})["output"]
    b = _post({"input": src, "crumb_level": 1})["output"]
    assert a == b


def test_fpe_referential_integrity():
    src = "let foo_bar = 1; let baz = foo_bar + foo_bar;"
    meta = _post({"input": src, "crumb_level": 0})["meta"]
    # foo_bar and baz are both ciphered; let is a keyword
    assert meta["unique_tokens_replaced"] >= 2


def test_fpe_keywords_preserved():
    src = "if (x) return None"
    out = _post({"input": src, "crumb_level": 0})["output"]
    assert "if" in out
    assert "return" in out
    assert "None" in out


def test_fpe_l3_skips_short_tokens():
    src = "user.account.balance"
    out = _post({"input": src, "crumb_level": 3})["output"]
    assert out == src


def test_fpe_l3_ciphers_proper_nouns():
    src = "AcmeCorpInvoiceProcessorService doStuff()"
    out = _post({"input": src, "crumb_level": 3})["output"]
    assert "AcmeCorp" not in out


# --- Injectivity regression: the "_" -> "H" alphabet collision ---------------
# _TOKEN_RE's identifier branch admits "_", but _ALPHABET_MIXED used to exclude it, so the sanitizer
# in _make_cipher mapped it via alphabet[ord("_") % 62] == alphabet[33] == "H".
# foo_bar and fooHbar therefore enciphered identically, and the map inversion
# (a dict comprehension) silently dropped one of them -- so /dehusk rewrote a
# diagnosis with the WRONG source identifier, with no error and no signal.


def test_fpe_underscore_and_H_do_not_collide():
    src = "let foo_bar = 1; let fooHbar = 2;"
    body = _post({"input": src, "crumb_level": 0, "options": {"emit_map": True}})
    originals = set(body["reidentify_map"].values())
    assert {"foo_bar", "fooHbar"} <= originals
    pseudonyms = [p for p, o in body["reidentify_map"].items() if o in ("foo_bar", "fooHbar")]
    assert len(set(pseudonyms)) == 2, "distinct identifiers must get distinct pseudonyms"


def test_fpe_reidentify_map_is_injective():
    # Underscore-dense source: the highest-risk input for the old collision.
    names = [f"svc_{i}_handler_{i}" for i in range(60)] + [f"svcH{i}HhandlerH{i}" for i in range(60)]
    src = "\n".join(f"var {n} = {i};" for i, n in enumerate(names))
    body = _post({"input": src, "crumb_level": 0, "options": {"emit_map": True}})
    # One line catches any silent drop in the inversion, from any future cause.
    assert len(body["reidentify_map"]) == body["meta"]["unique_tokens_replaced"]
    assert body["meta"]["pseudonym_collisions"] == 0


def test_fpe_alphabet_includes_underscore():
    # White-box: pins intent so a later "cleanup" cannot revert the alphabet.
    from app.solutions import fpe

    assert "_" in fpe._ALPHABET_MIXED


def test_fpe_collision_roundtrip_dehusks_both():
    src = "let foo_bar = 1; let fooHbar = 2;"
    body = _post({"input": src, "crumb_level": 0, "options": {"emit_map": True}})
    rmap = body["reidentify_map"]
    pseudo = {o: p for p, o in rmap.items()}
    diagnosis = f"Both {pseudo['foo_bar']} and {pseudo['fooHbar']} are unused."
    r = client.post("/dehusk", json={"input": diagnosis, "map": rmap})
    assert r.status_code == 200, r.text
    out = r.json()
    assert "foo_bar" in out["output"] and "fooHbar" in out["output"]
    assert out["substitutions"] == 2


def test_fpe_go_husk_parses():
    # SOL-2: pseudonyms could start with a digit, Go keywords such as defer/map/go
    # were enciphered, and number tails were read as identifiers (0o755 -> 0eorf),
    # so no Go husk parsed. Under the demo key `bp` also enciphered to `of`, a
    # spared keyword, so /dehusk rewrote every English "of" in a diagnosis.
    from app.solutions import fpe

    src = (
        "package main\n\n"
        "func run(dir string, bp int) error {\n"
        "\tdefer cleanup()\n"
        "\tm := map[string]int{}\n"
        "\tgo work(m)\n"
        "\tos.MkdirAll(dir, 0o755)\n"
        "\tx := 0x1F + 1_000 + bp\n"
        "\treturn nil\n"
        "}\n"
    )
    with patch.dict("os.environ", {"FPE_DEMO_KEY": "1"}):
        body = _post({"input": src, "crumb_level": 1, "options": {"emit_map": True}})
    out = body["output"]
    for pseudo in body["reidentify_map"]:
        assert pseudo[0].isalpha() or pseudo[0] == "_", pseudo
        assert pseudo not in fpe._BASELINE_KEYWORDS | fpe._STDLIB_NAMES, pseudo
    for kept in ("\tdefer ", "map[", "\tgo ", "0o755", "0x1F", "1_000"):
        assert kept in out
    if shutil.which("gofmt"):
        r = subprocess.run(["gofmt", "-e"], input=out, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


def test_fpe_refuses_pseudonym_equal_to_a_spared_token():
    # SOL-2: at crumb 3 the heuristic spares arbitrary short tokens, so a
    # pseudonym can equal a token left in plain text in the same input.
    from app.solutions import fpe

    for name in ("AbCdEf", "GhIjKl", "MnOpQr", "StUvWx"):
        pseudo = next(iter(fpe.husk(name, 3, {"emit_map": True})[1]["reidentify_map"]))
        if fpe._should_skip(pseudo, 3):
            break
    src = f"{name} = {pseudo}"
    with pytest.raises(ValueError, match="pseudonym collision"):
        fpe.husk(src, 3, {"emit_map": True})
    assert fpe.husk(src, 3, {})[1]["pseudonym_collisions"] == 1


def test_fpe_enciphers_template_interpolations():
    # SOL-3: a whole backtick literal passed through verbatim, so names inside
    # ${...} stayed in plain text beside their pseudonyms elsewhere in the file.
    src = 'const u = `${BASE}/reads/${readId}?q=${fmt("}", total)}`; use(readId, BASE, total);'
    out = _post({"input": src, "crumb_level": 1})["output"]
    for name in ("BASE", "readId", "fmt", "total"):
        assert name not in out
    assert '/reads/' in out and '?q=' in out and '"}"' in out



def test_fpe_quote_in_interpolation_regex_leaves_template_text_alone():
    # A quote inside a regex in ${...} paired with a later quote, and the walk then
    # enciphered the template's own text and string contents with the code's key.
    src = 'const h = `${s.replace(/"/g, "&quot;")} shows "quoted" text`; send(total);'
    out = _post({"input": src, "crumb_level": 1})["output"]
    assert '${s.replace(/"/g, "&quot;")} shows "quoted" text`' in out
    assert "total" not in out  # code after the template is still enciphered

def test_fpe_apostrophe_does_not_pair_across_lines():
    # SOL-1: the apostrophe in "Don't" paired with the one in "We'll" two lines
    # down, and every identifier in between passed through unenciphered.
    src = (
        "<p>Don't close this window.</p>\n"
        "<ClaimSummary adjudicationQueue={patientLedger.pendingClaims} />\n"
        "<p>We'll email you.</p>\n"
    )
    out = _post({"input": src, "crumb_level": 1})["output"]
    assert "patientLedger" not in out


def test_fpe_enciphers_non_ascii_identifiers_and_private_field_access():
    # SOL-5: the identifier branch was ASCII-only, so these passed through whole
    # or in plain-text fragments, and `#` in `this.#field` hid the rest of the line.
    body = _post({"input": "def 计算工资(员工): return 员工.基本工资 * größeFaktor", "crumb_level": 1})
    for name in ("计算工资", "员工", "基本工资", "ößeFaktor"):
        assert name not in body["output"]
    assert body["meta"]["non_ascii_identifiers"] == 4
    out = _post({"input": "this.#ledger += computeTariff(this.meter)", "crumb_level": 1})["output"]
    assert "computeTariff" not in out and "meter" not in out


def test_fpe_unterminated_quote_is_linear():
    # SOLV-1: the old alternation regex rescanned to the end from every escaped
    # quote, so this took tens of seconds. Nothing terminates, so nothing changes.
    src = "'" + "\\'" * 50000
    t0 = time.perf_counter()
    out = _post({"input": src, "crumb_level": 1})["output"]
    assert time.perf_counter() - t0 < 2
    assert out == src


def test_fpe_spares_ts_contextual_keywords_and_string_prefixes():
    # SOL-5: keyof/readonly/declare/satisfies were enciphered, and a two-letter
    # string prefix (rf"...", Rb'...') was read as an identifier; both broke the parse.
    src = (
        "declare const widgetCount: number;\n"
        "class Box { readonly width: number; }\n"
        "type K = keyof Box;\n"
        "const cfg = widgetCount satisfies number;\n"
        "msg = rf\"{widgetCount}\"\n"
        "raw = Rb'x'\n"
    )
    out = _post({"input": src, "crumb_level": 1})["output"]
    for kept in ("declare const", "readonly ", "keyof ", " satisfies ", 'rf"{', "Rb'x'"):
        assert kept in out, (kept, out)
    assert "widgetCount" not in out


FSTRING_SRC = r'''line = f"Total {invoice.amount_due!r:>{col_width}} for {acct_id:,.2f} {{as-is}}"
note = f"{ledger['key}']}" + rt'{tmpl_val}' + F"""x
{multi_val}"""
doc = f"""say "hi" to {greet_name}""" + "{plain_field}"
esc = f"\N{EM DASH} {dash_val} \{slash_val} {a_val != b_val}"
'''

# `rt'...'` is a template string, Python 3.14 syntax: ast.parse rejects it before then. The
# same source minus that one term runs on every supported Python (requires-python >= 3.11);
# the full source is checked as well where the interpreter can parse it.
FSTRING_SRC_PRE_314 = FSTRING_SRC.replace(" + rt'{tmpl_val}'", "")
assert FSTRING_SRC_PRE_314 != FSTRING_SRC


@pytest.mark.parametrize("src", [
    pytest.param(FSTRING_SRC_PRE_314, id="f-strings"),
    pytest.param(FSTRING_SRC, id="f-strings+t-string", marks=pytest.mark.skipif(
        sys.version_info < (3, 14), reason="t-strings are Python 3.14 syntax")),
])
def test_fpe_enciphers_fstring_replacement_fields(src):
    # SOL-5: an f-string passed through verbatim like any literal, so every name
    # in its replacement fields stayed in plain text (378 of 378 in husk-api's and
    # evals' own Python). The fields are code; the text, conversion and format
    # spec around them are not, and a plain "{...}" string is still a literal.
    import ast
    import warnings

    body = _post({"input": src, "crumb_level": 1, "options": {"emit_map": True}})
    out = body["output"]
    names = ["invoice", "amount_due", "col_width", "acct_id", "ledger",
             "multi_val", "greet_name", "dash_val", "slash_val", "a_val", "b_val"]
    if "tmpl_val" in src:
        names.append("tmpl_val")
    for name in names:
        assert name not in out, (name, out)
    for kept in ("Total {", "!r:>{", ":,.2f}", "{{as-is}}", "['key}']", 'say "hi" to {',
                 '"{plain_field}"', r"\N{EM DASH} {", " != "):
        assert kept in out, (kept, out)
    assert len(out) == len(src)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)   # the deliberate "\{"
        ast.parse(out)
    r = client.post("/dehusk", json={"input": out, "map": body["reidentify_map"]})
    assert r.json()["output"] == src


def test_fpe_options_language_sets_comment_syntax():
    # SOL-5: the tokenizer took both // and # as line comments in every language,
    # so Python floor division and a TS #private field hid the rest of their line
    # from encipherment (37 of 4,059 code names in this repo's own Python stayed
    # in plain text). options.language now picks the language's own syntax.
    py = "per_batch = items_sold // batch_size  # floor\n"
    out = _post({"input": py, "crumb_level": 1})["output"]
    assert "batch_size" in out                       # language-blind default: unchanged
    body = _post({"input": py, "crumb_level": 1, "options": {"language": "Python"}})
    assert "batch_size" not in body["output"] and "# floor" in body["output"]
    assert body["meta"]["lexer"] == "python"

    ts = (
        "#!/usr/bin/env node\n"
        "class Meter { #readingCache = 0; }\n"
        "const s = `a${isLive ? `b${innerVal}c}` : outerVal}d`;\n"
    )
    out = _post({"input": ts, "crumb_level": 1, "options": {"language": ".tsx"}})["output"]
    assert out.startswith("#!/usr/bin/env node\n")
    for name in ("readingCache", "isLive", "innerVal", "outerVal"):
        assert name not in out, (name, out)
    assert "`a${" in out and "c}` : " in out and "}d`;" in out

    go = "var q = `SELECT ${COL_NAME} FROM t` // raw string\nx := meterRead\n"
    body = _post({"input": go, "crumb_level": 1, "options": {"language": "go"}})
    assert "`SELECT ${COL_NAME} FROM t`" in body["output"]   # a Go raw string has no ${}
    assert "meterRead" not in body["output"]
    assert _post({"input": go, "crumb_level": 1, "options": {"language": "cobol"}})["meta"]["lexer"] == "default"


def test_fpe_spares_go_and_ts_builtin_types_from_crumb_1():
    # L1 spares the language's own names, but Go's predeclared types and TS's
    # primitives were enciphered at every level, so `(id string) (Holding, error)`
    # read as three unknown types (1,398 of 18,659 enciphered corpus tokens).
    src = (
        "func Get(id string, n int64) (Holding, error) { b := make([]byte, n); return nil, err }\n"
        "function total(xs: number[], ok: boolean): bigint | undefined { return unknownThing }\n"
    )
    out = _post({"input": src, "crumb_level": 1})["output"]
    for kept in (" string, n int64)", ", error)", "make([]byte", ": number[]", ": boolean", "bigint | undefined"):
        assert kept in out, (kept, out)
    for name in ("Holding", "unknownThing"):
        assert name not in out
    assert "string" not in _post({"input": src, "crumb_level": 0})["output"]   # L0 spares keywords only


C_SRC = '''#include <stdio.h>
#include "claims/adjudicate.h"
#  define MAX_CLAIMS 42
#pragma once
#if defined(MAX_CLAIMS)
typedef unsigned long claim_id;
#endif
static int deny_claim(const char *member, double amount) {
    if (amount > MAX_CLAIMS) return sizeof(claim_id);
    printf("%s", member); return 0;
}
'''

RUST_SRC = '''#![allow(dead_code)]
#[derive(Debug, Clone)]
pub struct Claim<'a> { member: &'a str, amount: f64 }
impl<'a> Claim<'a> {
    pub fn deny(&mut self, reason: &'a str) -> Option<&'a str> {
        let q = br#"SELECT "member_id" FROM claims"#; let ch = '\\''; let nl = b'\\n';
        'outer: loop { match self.member { _ => break 'outer } }
        None
    }
}
'''


def test_fpe_c_and_rust_lexers():
    # Unset, a C #define line was a "#" comment, so the macro's name stayed in plain
    # text while its uses were enciphered, and C's own keywords (typedef, unsigned,
    # double, sizeof) were enciphered. In Rust a lifetime's quote paired with the
    # next one on the line ('a> { member: &'), so the names between stayed in plain
    # text, and pub/mut/match were enciphered.
    import re

    blind = _post({"input": C_SRC, "crumb_level": 1})["output"]
    assert "#  define MAX_CLAIMS 42" in blind
    body = _post({"input": C_SRC, "crumb_level": 1, "options": {"language": "c", "emit_map": True}})
    out = body["output"]
    assert body["meta"]["lexer"] == "c"
    for name in ("MAX_CLAIMS", "claim_id", "deny_claim", "member", "amount"):
        assert not re.search(rf"\b{name}\b", out), (name, out)
    for kept in ("#include <stdio.h>", '#include "claims/adjudicate.h"', "#pragma once",
                 "#if defined(", "typedef unsigned long ", "(const char *", "double ",
                 "return sizeof(", 'printf("%s", '):
        assert kept in out, (kept, out)
    assert len(out) == len(C_SRC)
    r = client.post("/dehusk", json={"input": out, "map": body["reidentify_map"]})
    assert r.json()["output"] == C_SRC

    assert "member" in _post({"input": RUST_SRC, "crumb_level": 1})["output"]
    body = _post({"input": RUST_SRC, "crumb_level": 1, "options": {"language": "rs", "emit_map": True}})
    out = body["output"]
    assert body["meta"]["lexer"] == "rust"
    for name in ("Claim", "member", "amount", "reason", "dead_code", "outer"):
        assert not re.search(rf"\b{name}\b", out), (name, out)
    for kept in ("#![allow(", "#[derive(Debug, Clone)]", "pub struct ", "<'a> { ", ": &'a str, ",
                 ": f64 }", "(&mut self, ", "-> Option<&'a str>", 'br#"SELECT "member_id" FROM claims"#',
                 "'\\''", "b'\\n'", ": loop { match self.", "break '", "None"):
        assert kept in out, (kept, out)
    r = client.post("/dehusk", json={"input": out, "map": body["reidentify_map"]})
    assert r.json()["output"] == RUST_SRC


def test_fpe_java_and_kotlin_lexers():
    # A Kotlin string template passed through verbatim, so every name in it stayed
    # in plain text beside its pseudonym elsewhere on the line, and Java/Kotlin
    # keywords (synchronized, throws, long, double, data, override) were enciphered.
    import re

    kt = (
        "data class Claim(val memberId: String, val amount: Double) {\n"
        '    override fun toString(): String = "Due $memberId owes ${amount * rate} on ${ledger.period}, \\$5 $1"\n'
        "}\n"
    )
    assert "$memberId owes ${amount * rate}" in _post({"input": kt, "crumb_level": 1})["output"]
    body = _post({"input": kt, "crumb_level": 1, "options": {"language": "kotlin", "emit_map": True}})
    out = body["output"]
    assert body["meta"]["lexer"] == "kotlin"
    for name in ("Claim", "memberId", "amount", "rate", "ledger", "period"):
        assert not re.search(rf"\b{name}\b", out), (name, out)
    for kept in ("data class ", "(val ", ": String, val ", ": Double)", "override fun toString(): String",
                 '= "Due $', " owes ${", " * ", "} on ${", ", \\$5 $1\""):
        assert kept in out, (kept, out)
    r = client.post("/dehusk", json={"input": out, "map": body["reidentify_map"]})
    assert r.json()["output"] == kt

    java = (
        "@Override\n"
        "public synchronized boolean denyClaim(final long memberId, double amount) throws ClaimException {\n"
        "    char tier = 'g'; short n = 1; List<String> reasons = new ArrayList<>();\n"
        "    return amount > MAX_CLAIMS && reasons.isEmpty();\n"
        "}\n"
    )
    out = _post({"input": java, "crumb_level": 1, "options": {"language": "java"}})["output"]
    for name in ("denyClaim", "memberId", "amount", "ClaimException", "tier", "reasons", "MAX_CLAIMS"):
        assert not re.search(rf"\b{name}\b", out), (name, out)
    for kept in ("@Override\n", "public synchronized boolean ", "(final long ", ", double ", ") throws ",
                 "char ", "short n", "List<String> ", "new ArrayList<>()", ".isEmpty()"):
        assert kept in out, (kept, out)


CS_SRC = '''#define CLAIMS_AUDIT
#nullable enable
#region Adjudication
public sealed class ClaimService {
    public decimal Deny(string memberId, decimal amount) {
#if CLAIMS_AUDIT
        Console.WriteLine($"Member {memberId} owes {amount,10:C2} of {ledger.Total(memberId)!.Value} {{as-is}}");
        var path = $@"C:\\claims\\{memberId}.json"; var raw = @"C:\\{notAHole}";
#endif
        return amount;
    }
}
#endregion
'''


def test_fpe_csharp_lexer():
    # Language-blind, every C# preprocessor line was a "#" comment (the #define'd
    # name and the #region title stayed in plain text) and an interpolated
    # string passed through verbatim with every name in its holes; C#'s type
    # keywords (decimal, string at crumb 0) were enciphered.
    import re

    blind = _post({"input": CS_SRC, "crumb_level": 1})["output"]
    assert "#define CLAIMS_AUDIT" in blind and "{memberId}" in blind
    body = _post({"input": CS_SRC, "crumb_level": 0, "options": {"language": "c#", "emit_map": True}})
    out = body["output"]
    assert body["meta"]["lexer"] == "csharp"
    for name in ("CLAIMS_AUDIT", "Adjudication", "ClaimService", "Deny", "memberId", "amount",
                 "ledger", "Total", "path"):
        assert not re.search(rf"\b{name}\b", out), (name, out)
    for kept in ("#define ", "#nullable enable\n", "#region ", "#if ", "#endif\n", "#endregion\n",
                 "public sealed class ", "public decimal ", "(string ", ", decimal ",
                 '($"Member {', ",10:C2} of {", ")!.", " {{as-is}}\");", '$@"C:\\claims\\{',
                 '}.json";', '@"C:\\{notAHole}";'):
        assert kept in out, (kept, out)
    r = client.post("/dehusk", json={"input": out, "map": body["reidentify_map"]})
    assert r.json()["output"] == CS_SRC


def test_fpe_rust_block_comments_nest():
    # LIMITATIONS "Not handled": a Rust comment closed at its first */, so the
    # rest of a nested comment was enciphered as code and its */ left dangling.
    src = "/* a /* b */ c_word */ fn tally() {}"
    comment = "/* a /* b */ c_word */"
    body = _post({"input": src, "crumb_level": 1, "options": {"language": "rust", "emit_map": True}})
    out = body["output"]
    assert out.startswith(comment + " fn ") and "tally" not in out
    r = client.post("/dehusk", json={"input": out, "map": body["reidentify_map"]})
    assert r.json()["output"] == src
    # Other languages keep the close-at-first-*/ rule.
    c_out = _post({"input": src, "crumb_level": 1, "options": {"language": "c"}})["output"]
    assert c_out.startswith("/* a /* b */ ") and "c_word" not in c_out
    # Comments that never close: without the one-failure rule each opener
    # would rescan to the end of the input.
    big = "/* x " * 36000
    t0 = time.perf_counter()
    _post({"input": big, "crumb_level": 1, "options": {"language": "rust"}})
    assert time.perf_counter() - t0 < 1


def test_fpe_spare_keeps_the_callers_words_and_never_reuses_them():
    # options.spare: names the caller declares public stay in plain text, with
    # the same pseudonym for everything else as without it.
    src = "resp = http.Get(patron_url)\nledger.post(resp.StatusCode)"
    spare = ["http", "Get", "StatusCode"]
    body = _post({"input": src, "crumb_level": 1, "options": {"spare": spare, "emit_map": True}})
    out = body["output"]
    assert "http.Get(" in out and ".StatusCode)" in out
    assert "patron_url" not in out and "ledger" not in out
    assert body["meta"]["caller_spared_words"] == 3
    plain = _post({"input": src, "crumb_level": 1, "options": {"emit_map": True}})
    assert {v: k for k, v in body["reidentify_map"].items()}["ledger"] == \
        {v: k for k, v in plain["reidentify_map"].items()}["ledger"]
    # A spared word is reserved: no identifier may be enciphered onto it, or
    # the map could not tell the two apart. `ledger` enciphers to some
    # pseudonym P; sparing P forces the cipher to walk on.
    taken = {v: k for k, v in plain["reidentify_map"].items()}["ledger"]
    moved = _post({"input": src, "crumb_level": 1, "options": {"spare": [taken], "emit_map": True}})
    assert taken not in moved["reidentify_map"]
    # Anything but a list of strings is refused, not guessed at.
    for bad in ("http", [1, 2]):
        r = client.post("/husk/fpe", json={"input": src, "options": {"spare": bad}})
        assert r.status_code == 500 and "options.spare" in r.json()["detail"]
