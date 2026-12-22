package drive

import (
	"log/slog"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestAnalysisUnitScopesPendingToItsOwnMarkers(t *testing.T) {
	dir := t.TempDir()
	f := filepath.Join(dir, "2-stride-analysis.md")
	body := "## Engine\n<!-- PENDING: component-engine-meta -->\n<!-- PENDING: component-engine-t1 -->\n" +
		"## Sandbox\n<!-- PENDING: component-sandbox-t1 -->\n"
	if err := os.WriteFile(f, []byte(body), 0o644); err != nil {
		t.Fatal(err)
	}
	eng, sbx := analysisUnit("Engine"), analysisUnit("Sandbox")
	if eng.complete(dir) || sbx.complete(dir) {
		t.Fatal("both units should be pending")
	}
	if err := os.WriteFile(f, []byte("## Engine\nok\n## Sandbox\n<!-- PENDING: component-sandbox-t1 -->\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	if !eng.complete(dir) {
		t.Error("Engine unit should be complete once its own markers are gone")
	}
	if sbx.complete(dir) {
		t.Error("Sandbox unit must stay pending")
	}
}

func TestSlugOfAndNoPrefixCollision(t *testing.T) {
	if slugOf("Tool Registry") != "tool-registry" {
		t.Fatal("slug")
	}
	// "engine" must not claim "engine-x"'s markers.
	u := analysisUnit("Engine")
	if u.markerRe.MatchString("<!-- PENDING: component-engine-x-t1 -->") {
		t.Fatal("unit Engine matched Engine-X's marker")
	}
}

const unitsSkillDir = "../skills/builtin/threat-modeling"

const unitsArch = "## Key Components\n\n| Component | Type |\n|---|---|\n| Engine | Process |\n"

const unitsSummary = "## Summary\n\n| Component | S | Total | T1 | T2 | T3 |\n|---|---|---|---|---|---|\n"

func unitsRun(t *testing.T, analysis string) (*State, string, string) {
	t.Helper()
	if pythonExe() == "" {
		t.Skip("no python interpreter")
	}
	dir := t.TempDir()
	f := filepath.Join(dir, "2-stride-analysis.md")
	for path, body := range map[string]string{filepath.Join(dir, "0.1-architecture.md"): unitsArch, f: analysis} {
		if err := os.WriteFile(path, []byte(body), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	return &State{SkillDir: unitsSkillDir, Logger: slog.New(slog.DiscardHandler)}, dir, f
}

func readString(t *testing.T, path string) string {
	t.Helper()
	b, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	return string(b)
}

// A run whose analysis was written in one pass, with headings that do not
// match the component names, must keep the counts it already has.
func TestAnalysisUnitsLeaveASinglePassAnalysisAlone(t *testing.T) {
	body := unitsSummary + "| Engine | 1 | 1 | 0 | 1 | 0 |\n\n## Engine (core)\n\n#### Tier 2\n| T7 | Spoofing |\n"
	st, dir, f := unitsRun(t, body)
	if units := expandAnalysisUnits(st, dir); len(units) != 0 {
		t.Fatalf("expanded %d units for an analysis that was never split", len(units))
	}
	finishAnalysisUnits(st, dir)
	if got := readString(t, f); got != body {
		t.Fatalf("analysis rewritten:\n%s", got)
	}
}

func TestAnalysisUnitsNumberAndSummarizeUntilFindingsExist(t *testing.T) {
	st, dir, f := unitsRun(t, unitsSummary+"<!-- PENDING: summary -->\n\n<!-- PENDING: component-sections -->\n")
	if units := expandAnalysisUnits(st, dir); len(units) != 1 {
		t.Fatalf("units = %d, want 1", len(units))
	}
	filled := readString(t, f)
	for _, m := range []string{"meta", "t1", "t2", "t3"} {
		row := "done"
		if m == "t2" {
			row = "| T9 | Spoofing | x | a.go:1 | Internal Network | m | r | Low |"
		}
		filled = strings.Replace(filled, "<!-- PENDING: component-engine-"+m+" -->", row, 1)
	}
	if err := os.WriteFile(f, []byte(filled), 0o644); err != nil {
		t.Fatal(err)
	}
	// Resuming an already-expanded run still yields its units.
	if units := expandAnalysisUnits(st, dir); len(units) != 1 {
		t.Fatalf("resumed units = %d, want 1", len(units))
	}
	finishAnalysisUnits(st, dir)
	done := readString(t, f)
	if !strings.Contains(done, "| T1 | Spoofing") || !strings.Contains(done, "| Engine | 1 | 1 | 0 | 1 | 0 |") {
		t.Fatalf("not renumbered and summarized:\n%s", done)
	}

	// Once findings cite threat ids, the ids must not move.
	if err := os.WriteFile(filepath.Join(dir, "3-findings.md"), []byte("### FIND-01: x\nT1\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	later := done + "| T5 | Spoofing | later row |\n"
	if err := os.WriteFile(f, []byte(later), 0o644); err != nil {
		t.Fatal(err)
	}
	finishAnalysisUnits(st, dir)
	if got := readString(t, f); got != later {
		t.Fatalf("ids moved after findings were written:\n%s", got)
	}
}
