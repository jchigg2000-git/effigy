// canon_ts.mjs — TS/TSX span classifier for evals/canonicalize.py.
//
// Emits the spans of one TypeScript or TSX file as JSON and NOTHING ELSE. It
// holds no allowlist, no naming scheme, and no gate; all policy lives in
// canonicalize.py.
//
// The TS compiler API rather than a regex, because three span kinds in this
// corpus are not lexically decidable and each is a live leak:
//   * JSX text  — `<h1>qsolog</h1>` is the domain name as a text node.
//   * Regex literals — `/^X[0-9][A-Z]{3}$/` IS the ham callsign format, and a
//     regex tokenizer that does not know regex literals leaves it verbatim.
//   * Template literals with substitutions — treating the whole thing as one
//     opaque string deletes live calls from the call graph.
// It also decides JSX attribute position, which the allowlist depends on:
// `value` on a <input> is platform vocabulary, `read` on a <ReadDetail> is not.
//
//   node evals/canon/canon_ts.mjs <file.tsx>
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);

// verify_domains.py already depends on a local tsc from this same install, so
// this is existing practice rather than new debt. Fail loudly, never skip:
// a silently skipped classifier would ship an uncanonicalised artifact.
let ts;
try {
  ts = require(path.join(here, "../../corpus/stacks/app/node_modules/typescript"));
} catch {
  try {
    ts = require("typescript");
  } catch {
    console.error(
      "typescript not found. Run: npm ci --prefix corpus/stacks/app\n" +
        "(node_modules/ is gitignored; verify_domains.py has the same dependency.)"
    );
    process.exit(3);
  }
}

const file = process.argv[2];
if (!file) {
  console.error("usage: node canon_ts.mjs <file.ts|tsx>");
  process.exit(2);
}
const text = readFileSync(file, "utf8");
const kind = file.endsWith(".tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS;
const sf = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true, kind);

// A one-file program, only for the binder's scopes: noResolve and noLib, and a
// host that serves this file and nothing else, so no import is ever followed.
// Bindings used to be keyed on identifier text, so `const url = survey` after
// `import { url }` was the import, and so was `url.fathomLine` (HAR-7).
const options = { noResolve: true, noLib: true, types: [], jsx: ts.JsxEmit.Preserve, allowJs: false };
const host = {
  getSourceFile: (name) => (name === file ? sf : undefined),
  getDefaultLibFileName: () => "lib.d.ts",
  writeFile: () => {},
  getCurrentDirectory: () => "",
  getCanonicalFileName: (name) => name,
  useCaseSensitiveFileNames: () => true,
  getNewLine: () => "\n",
  fileExists: (name) => name === file,
  readFile: (name) => (name === file ? text : undefined),
};
const checker = ts.createProgram([file], options, host).getTypeChecker();
const K = ts.SyntaxKind;
const IMPORT_DECL = new Set([K.ImportSpecifier, K.NamespaceImport, K.ImportClause]);
// Declarations that introduce a binding in a scope. A property is not one: a
// key `url: 1` or a member `o.url` has no scope, so it keeps the text rule.
const LOCAL_DECL = new Set([
  K.VariableDeclaration, K.Parameter, K.BindingElement, K.FunctionDeclaration,
  K.FunctionExpression, K.ClassDeclaration, K.ClassExpression, K.InterfaceDeclaration,
  K.TypeAliasDeclaration, K.EnumDeclaration, K.ModuleDeclaration, K.TypeParameter,
]);

function classify(sym, depth = 0) {
  const decls = (sym && sym.declarations) || [];
  if (!decls.length) return null;
  if (decls.some((d) => IMPORT_DECL.has(d.kind))) return "import";
  // `{ url }` names its property after a binding, so the property follows it.
  if (depth === 0 && decls.every((d) => d.kind === K.ShorthandPropertyAssignment)) {
    const vals = decls.map((d) => classify(checker.getShorthandAssignmentValueSymbol(d), 1));
    return vals.every((v) => v === vals[0]) ? vals[0] : null;
  }
  return decls.every((d) => LOCAL_DECL.has(d.kind) && d.getSourceFile() === sf) ? "local" : null;
}

// "import" when the identifier resolves to an import binding, "local" when it
// resolves to another binding declared in this file, null when the binder
// cannot say (a member of an unresolved type): null keeps the text rule.
function bindingOf(id) {
  const p = id.parent;
  try {
    if (p && ts.isShorthandPropertyAssignment(p) && p.name === id) {
      return classify(checker.getShorthandAssignmentValueSymbol(p), 1);
    }
    if (p && ts.isExportSpecifier(p) && (p.propertyName || p.name) === id && !p.parent.parent.moduleSpecifier) {
      return classify(checker.getExportSpecifierLocalTargetSymbol(p), 1);
    }
    return classify(checker.getSymbolAtLocation(id));
  } catch {
    return null;
  }
}

const spans = [];
const seenComment = new Set();
const externalBindings = new Set();
const relativeBindings = new Set();

const isIntrinsic = (tag) => {
  if (!tag) return false;
  const t = tag.getText ? tag.getText() : "";
  return /^[a-z]/.test(t) && !t.includes(".");
};

// JSX text is not trivia, but the comment scanner does not know that: asked at
// the start of `<p>// note</p>`'s text node, it reports `// note` as a comment,
// which then overlaps the JSX_TEXT span. Filled in by pre() below.
const jsxTextStarts = new Set();

function addComments(node) {
  const full = node.getFullStart();
  if (jsxTextStarts.has(full)) return;
  for (const fn of [ts.getLeadingCommentRanges, ts.getTrailingCommentRanges]) {
    const ranges = fn(text, full) || [];
    for (const r of ranges) {
      if (seenComment.has(r.pos)) continue;
      seenComment.add(r.pos);
      spans.push({ kind: "COMMENT", off: r.pos, end: r.end, text: text.slice(r.pos, r.end) });
    }
  }
}

// Import/export bindings first, so identifier classification can consult them.
function collectBindings(node) {
  const spec = node.moduleSpecifier;
  if (!spec || !ts.isStringLiteral(spec)) return;
  const external = !spec.text.startsWith(".");
  const bucket = external ? externalBindings : relativeBindings;
  const clause = node.importClause;
  if (clause) {
    if (clause.name) bucket.add(clause.name.text);
    const nb = clause.namedBindings;
    if (nb) {
      if (ts.isNamespaceImport(nb)) bucket.add(nb.name.text);
      else if (ts.isNamedImports(nb)) for (const el of nb.elements) bucket.add(el.name.text);
    }
  }
  spans.push({
    kind: "MODULE_SPECIFIER",
    off: spec.getStart(sf),
    end: spec.getEnd(),
    text: spec.getText(sf),
    external,
  });
}
(function pre(node) {
  if (ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) collectBindings(node);
  if (node.kind === ts.SyntaxKind.JsxText) jsxTextStarts.add(node.getFullStart());
  ts.forEachChild(node, pre);
})(sf);

const moduleSpecifierOffsets = new Set(
  spans.filter((s) => s.kind === "MODULE_SPECIFIER").map((s) => s.off)
);

// Comments hang off TOKENS, not nodes. forEachChild never visits punctuation,
// so a comment whose next token is `)`, `]` or `}` (including the `}` of a JSX
// `{/* ... */}`) sits at no node's full start, and was once copied through
// verbatim. getChildren() yields every token; seenComment dedupes. JSDoc
// children are skipped: their positions lie inside a comment already collected.
(function comments(node) {
  if (node.kind >= ts.SyntaxKind.FirstJSDocNode && node.kind <= ts.SyntaxKind.LastJSDocNode) return;
  addComments(node);
  for (const child of node.getChildren(sf)) comments(child);
})(sf);

(function walk(node) {
  if (ts.isIdentifier(node) || ts.isPrivateIdentifier(node)) {
    const p = node.parent;
    const rec = {
      kind: "IDENT",
      off: node.getStart(sf),
      end: node.getEnd(),
      text: node.text ?? node.getText(sf),
    };
    if (p && (ts.isJsxOpeningElement(p) || ts.isJsxSelfClosingElement(p) || ts.isJsxClosingElement(p)) && p.tagName === node) {
      rec.role = isIntrinsic(node) ? "jsx_tag_intrinsic" : "jsx_tag_component";
    } else if (p && ts.isJsxAttribute(p) && p.name === node) {
      const owner = p.parent && p.parent.parent;
      rec.role = owner && isIntrinsic(owner.tagName) ? "jsx_attr_intrinsic" : "jsx_attr_component";
    } else if (p && ts.isPropertyAccessExpression(p) && p.name === node) {
      rec.role = "member";
      if (ts.isIdentifier(p.expression)) {
        rec.base = p.expression.text;
        if (bindingOf(p.expression) === "local") rec.base_local = true;
      }
    } else if (p && ts.isQualifiedName(p) && p.right === node) {
      rec.role = "member";
      if (ts.isIdentifier(p.left)) {
        rec.base = p.left.text;
        if (bindingOf(p.left) === "local") rec.base_local = true;
      }
    } else {
      rec.role = "plain";
    }
    if (externalBindings.has(rec.text) || relativeBindings.has(rec.text)) {
      if (bindingOf(node) === "local") {
        rec.local = true;
      } else {
        if (externalBindings.has(rec.text)) rec.external_binding = true;
        if (relativeBindings.has(rec.text)) rec.relative_binding = true;
      }
    }
    spans.push(rec);
  } else if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) {
    if (!moduleSpecifierOffsets.has(node.getStart(sf))) {
      spans.push({ kind: "STRING", off: node.getStart(sf), end: node.getEnd(), text: node.getText(sf) });
    }
  } else if (ts.isTemplateHead(node) || ts.isTemplateMiddle(node) || ts.isTemplateTail(node)) {
    spans.push({ kind: "TEMPLATE_PART", off: node.getStart(sf), end: node.getEnd(), text: node.getText(sf) });
  } else if (ts.isRegularExpressionLiteral(node)) {
    spans.push({ kind: "REGEX", off: node.getStart(sf), end: node.getEnd(), text: node.getText(sf) });
  } else if (ts.isNumericLiteral(node) || ts.isBigIntLiteral(node)) {
    spans.push({ kind: "NUMBER", off: node.getStart(sf), end: node.getEnd(), text: node.getText(sf) });
  } else if (node.kind === ts.SyntaxKind.JsxText) {
    if (node.getText(sf).trim().length) {
      spans.push({ kind: "JSX_TEXT", off: node.getStart(sf), end: node.getEnd(), text: node.getText(sf) });
    }
  }
  ts.forEachChild(node, walk);
})(sf);

// Syntax-error check, mirroring verify_domains.py: only TS1xxx counts.
const syntactic = sf.parseDiagnostics || [];
const fatal = syntactic.filter((d) => d.code >= 1000 && d.code < 2000);

// The compiler's own keyword table, for the gate's text-level word scan.
// Language-owned facts, not policy: keywords are never IDENT spans, so without
// this the gate could not tell `const` from a word that leaked out of a comment.
const keywords = [];
for (let k = ts.SyntaxKind.FirstKeyword; k <= ts.SyntaxKind.LastKeyword; k++) {
  const s = ts.tokenToString(k);
  if (s) keywords.push(s);
}

spans.sort((a, b) => a.off - b.off);
process.stdout.write(
  JSON.stringify({
    spans,
    external_bindings: [...externalBindings].sort(),
    relative_bindings: [...relativeBindings].sort(),
    syntax_errors: fatal.map((d) => `TS${d.code}`),
    keywords,
    typescript_version: ts.version,
  })
);
