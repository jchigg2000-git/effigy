"""HAR-7, TS half: a local that shadows an import is not the import.

canon_ts.mjs keyed bindings on identifier text, so after `import { url } from "node:url"` a local
`const url = survey` was flagged as the external binding and the member selected on it, a domain
field, survived as external API. Needs node and the TypeScript install that canon_ts.mjs uses.
"""
import shutil

import pytest

import canonicalize as C

pytestmark = pytest.mark.skipif(
    not shutil.which("node") or not (C.ROOT / "corpus/stacks/app/node_modules/typescript").is_dir(),
    reason="needs node and corpus/stacks/app/node_modules/typescript (npm ci --prefix corpus/stacks/app)",
)

SHADOWED = """\
import { url } from "node:url";
import * as path from "node:path";

interface Survey { fathomLine: number }

export function depth(survey: Survey): string {
  const url = survey;
  return path.join(String(url.fathomLine), "x");
}

export function link(s: string) {
  return url(s);
}
"""


def test_ts_local_shadowing_an_import_is_canonicalised(tmp_path):
    path = tmp_path / "gauge.ts"
    path.write_text(SHADOWED, encoding="utf-8")
    out, census = C.canonicalize(path, "ts")
    assert "fathomLine" not in out
    assert "const url" not in out
    # The real imports are still external API.
    assert "return url(" in out and "path.join(" in out
    C.gate(path, "ts", SHADOWED, out, census, tmp_path / "out.ts")
