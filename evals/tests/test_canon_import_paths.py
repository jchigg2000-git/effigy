"""G4 looks for the module name inside preserved third-party import paths too.

External paths are kept verbatim because every domain shares them; a dependency named after
the file's own module (`github.com/acme/tidepool-shared`) is not shared, and used to pass G4
because the preserved paths were masked out before the name search.
"""
import shutil

import pytest

import canonicalize as C

pytestmark = pytest.mark.skipif(
    not (C.CANON / "canon_go").exists() or not shutil.which("gofmt"),
    reason="needs the gitignored evals/canon/canon_go binary and gofmt",
)

GAUGE = """\
package gauge

import "github.com/acme/tidepool-shared/units"

const unit = "fathom"

func Depth(f float64) float64 {
\treturn units.FathomsToMeters(f)
}
"""


def test_module_named_dependency_path_fails_g4(tmp_path):
    (tmp_path / "go.mod").write_text("module tidepool\n\ngo 1.22\n", encoding="utf-8")
    path = tmp_path / "gauge.go"
    path.write_text(GAUGE, encoding="utf-8")
    out, census = C.canonicalize(path, "go")
    assert '"github.com/acme/tidepool-shared/units"' in out  # preserved by design
    with pytest.raises(C.GateFailure, match="G4 name survived: 'tidepool'"):
        C.gate(path, "go", GAUGE, out, census, tmp_path / "out.go")


# HAR-7, Go half. A local that shadows an import name was classified by text alone: every
# `url` was the import, so the member selected on a local `url` (a domain field) survived.
SHADOWED = """\
package gauge

import (
\t"github.com/acme/shared/units"
\t"net/url"
)

const unit = "fathom"

type survey struct{ FathomLine float64 }

func Depth(f float64) float64 {
\turl := survey{}
\turl.FathomLine = f
\treturn units.ToMeters(url.FathomLine)
}

func Link(s string) (*url.URL, error) {
\treturn url.Parse(s)
}
"""


def test_go_local_shadowing_an_import_is_canonicalised(tmp_path):
    (tmp_path / "go.mod").write_text("module tidepool\n\ngo 1.22\n", encoding="utf-8")
    path = tmp_path / "gauge.go"
    path.write_text(SHADOWED, encoding="utf-8")
    out, census = C.canonicalize(path, "go")
    assert "FathomLine" not in out
    assert "url.Parse" in out and "*url.URL" in out  # the real import is still external API
    C.gate(path, "go", SHADOWED, out, census, tmp_path / "out.go")


def test_module_named_import_alias_fails_g4(tmp_path):
    # An external binding is preserved (preregistration A4), so masking preserved tokens hid a
    # binding that IS the module name from G4: `tidepool "github.com/acme/shared/units"`.
    (tmp_path / "go.mod").write_text("module tidepool\n\ngo 1.22\n", encoding="utf-8")
    src = GAUGE.replace('"github.com/acme/tidepool-shared/units"', 'tidepool "github.com/acme/shared/units"')
    src = src.replace("units.", "tidepool.")
    path = tmp_path / "gauge.go"
    path.write_text(src, encoding="utf-8")
    out, census = C.canonicalize(path, "go")
    with pytest.raises(C.GateFailure, match="G4 name survived: 'tidepool'"):
        C.gate(path, "go", src, out, census, tmp_path / "out.go")
