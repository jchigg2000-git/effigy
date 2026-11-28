"""G4 looks for the module name inside preserved third-party import paths too.

External paths are kept verbatim because every domain shares them; a dependency named after
the file's own module (`github.com/acme/tidepool-shared`) is not shared, and used to pass G4
because the preserved paths were masked out before the name search.
"""
import os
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


def test_stale_go_binary_is_refused(tmp_path):
    # The binary is gitignored: one built before canon_go.go last changed ran without error and
    # silently lacked the `local` marking above, so the shadowed member survived.
    for name in ("canon_go.go", "canon_go"):
        shutil.copy2(C.CANON / name, tmp_path / name)
    src = (tmp_path / "canon_go.go").stat().st_mtime
    os.utime(tmp_path / "canon_go", (src - 3600, src - 3600))
    with pytest.raises(C.GateFailure, match=r"stale .*go build -o canon_go"):
        C.go_binary(tmp_path)
    os.utime(tmp_path / "canon_go", (src + 1, src + 1))
    assert C.go_binary(tmp_path) == tmp_path / "canon_go"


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


# G11 counted the source's string literals with the regex counter, import paths included, but an
# external import path is preserved verbatim and can never become a `str_` placeholder.
IMPORT_ONLY = """\
package gauge

import "github.com/acme/units"

func Depth(f float64) float64 {
\treturn units.ToMeters(f)
}
"""


def test_file_whose_only_literals_are_import_paths_passes_g11(tmp_path):
    (tmp_path / "go.mod").write_text("module tidepool\n\ngo 1.22\n", encoding="utf-8")
    path = tmp_path / "gauge.go"
    path.write_text(IMPORT_ONLY, encoding="utf-8")
    out, census = C.canonicalize(path, "go")
    assert "str_" not in out
    C.gate(path, "go", IMPORT_ONLY, out, census, tmp_path / "out.go")


def test_real_literal_without_a_placeholder_still_fails_g11(tmp_path):
    (tmp_path / "go.mod").write_text("module tidepool\n\ngo 1.22\n", encoding="utf-8")
    src = IMPORT_ONLY.replace("\treturn units", '\tconst unit = "fathom"\n\treturn units')
    path = tmp_path / "gauge.go"
    path.write_text(src, encoding="utf-8")
    out, census = C.canonicalize(path, "go")
    silent = out.replace('"str_0001"', '"ident_0099"')  # as if the string handler never fired
    with pytest.raises(C.GateFailure, match="G11 source had string literals"):
        C.gate(path, "go", src, silent, census, tmp_path / "out.go")
