package drive

import (
	"context"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"time"
)

// Per-component units for the framework-analysis phase.
//
// Live runs of a 3B-active local model showed phase 3 as the one phase that
// never converged: a single fresh context asked to write every component's
// tiered threat tables spent 140 tool rounds re-researching and wrote nothing.
// Splitting the job is the fix that does not depend on the model getting
// better at long structured writes: one fresh context per component, each
// seeded with a deterministic evidence brief (so there is little left to
// research), a narrow tool surface (no glob/ls/shell to wander with), and a
// tiny unit of work (four keyed markers). Counts and ids are then derived by
// script, not authored.

// unitPhaseTools is deliberately smaller than fillPhaseTools: no glob/ls. The
// brief names the anchor files, so the model reads them with read_file/grep.
var unitPhaseTools = []string{"read_file", "grep", "edit_file", "edit_section", "fill_marker"}

// unitReadBudget is the number of read_file/grep calls the unit prompt allows
// before the model must write. It is advisory (prompt-level); the narrow tool
// set and the per-unit marker scope are what the harness actually enforces.
const unitReadBudget = 6

var stridePath = regexp.MustCompile(`^2-stride[a-z-]*-analysis\.md$`)

// expandedSentinel is what components.py expand leaves in the analysis file.
// Without it (or the marker expand replaces) the analysis was written in one
// pass, and rebuilding its ids and counts from headings could destroy them.
const expandedSentinel = "<!-- components.py: expanded -->"

// findingHeading matches a written finding block, which cites threat ids.
var findingHeading = regexp.MustCompile(`(?m)^###\s+FIND-\d`)

func componentsScript(skillDir string) string {
	return filepath.Join(skillDir, "components.py")
}

// runComponents runs components.py <sub> <args...> and returns its stdout.
func runComponents(skillDir, sub string, args ...string) (string, error) {
	py := pythonExe()
	if py == "" {
		return "", fmt.Errorf("no python interpreter")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	full := append([]string{"-I", componentsScript(skillDir), sub}, args...)
	out, err := exec.CommandContext(ctx, py, full...).Output()
	return string(out), err
}

// expandAnalysisUnits splits the STRIDE analysis phase into one unit per Key
// Component. It returns nil — leaving the phase to run as before — for any
// other framework, a missing interpreter, or any script failure.
func expandAnalysisUnits(st *State, runDir string) []Phase {
	if runDir == "" {
		return nil
	}
	files, _ := filepath.Glob(filepath.Join(runDir, "2-*-analysis.md"))
	if len(files) == 0 || !stridePath.MatchString(filepath.Base(files[0])) {
		return nil
	}
	body, err := os.ReadFile(files[0])
	if err != nil || (!strings.Contains(string(body), "<!-- PENDING: component-sections -->") &&
		!strings.Contains(string(body), expandedSentinel)) {
		return nil
	}
	if _, err := runComponents(st.SkillDir, "expand", runDir); err != nil {
		st.Logger.Warn("phased drive: component expansion failed; running analysis as one phase", "err", err)
		return nil
	}
	list, err := runComponents(st.SkillDir, "list", runDir)
	if err != nil {
		return nil
	}
	var units []Phase
	for _, name := range strings.Split(strings.TrimSpace(list), "\n") {
		name = strings.TrimSpace(name)
		if name == "" {
			continue
		}
		units = append(units, analysisUnit(name))
	}
	return units
}

func slugOf(name string) string {
	return strings.Trim(regexp.MustCompile(`[^a-z0-9]+`).ReplaceAllString(strings.ToLower(name), "-"), "-")
}

func analysisUnit(component string) Phase {
	s := slugOf(component)
	return Phase{
		name:     "analysis-" + s,
		globs:    []string{"2-*-analysis.md"},
		tools:    unitPhaseTools,
		markerRe: regexp.MustCompile(`<!-- PENDING: component-` + regexp.QuoteMeta(s) + `-(meta|t1|t2|t3) -->`),
		promptFn: func(p PhaseParams) string { return phasePromptAnalysisUnit(p, component) },
	}
}

// finishAnalysisUnits runs after the units: renumber threat ids file-globally
// and fill the Summary table from the rows. Both are idempotent. They are
// skipped for an analysis that was never split, while any per-component marker
// is still pending, and once findings cite the ids.
func finishAnalysisUnits(st *State, runDir string) {
	if runDir == "" {
		return
	}
	files, _ := filepath.Glob(filepath.Join(runDir, "2-*-analysis.md"))
	if len(files) == 0 || !stridePath.MatchString(filepath.Base(files[0])) {
		return
	}
	raw, err := os.ReadFile(files[0])
	if err != nil || !strings.Contains(string(raw), expandedSentinel) ||
		strings.Contains(string(raw), "<!-- PENDING: component-") {
		return
	}
	if findings, err := os.ReadFile(filepath.Join(runDir, "3-findings.md")); err == nil && findingHeading.Match(findings) {
		return
	}
	if _, err := runComponents(st.SkillDir, "renumber", runDir); err != nil {
		st.Logger.Warn("phased drive: renumber failed", "err", err)
		return
	}
	if _, err := runComponents(st.SkillDir, "summary", runDir); err != nil {
		st.Logger.Warn("phased drive: summary fill failed", "err", err)
	}
}

func phasePromptAnalysisUnit(p PhaseParams, component string) string {
	s := slugOf(component)
	brief, err := runComponents(p.skillDir, "brief", p.runDir, component)
	if err != nil {
		brief = "(brief unavailable — read 0.1-architecture.md and 1-model.md for this component's rows)"
	}
	return fmt.Sprintf(`Continue the threat model — STRIDE analysis, ONE component: `+"`%s`"+`. Run directory: `+"`%s`"+`. Work non-interactively.

The evidence you need is already gathered below. You may spend at most %d read_file/grep calls, only to confirm a specific line in this component's anchor files so each Evidence cell can cite `+"`path:line`"+`. Do not explore the repository, and do not touch any other component.

Edit `+"`2-*-analysis.md`"+`. It holds exactly four markers for this component — fill each with ONE `+"`fill_marker`"+` (by key) or `+"`edit_file`"+` call, then stop:
1. `+"`component-%s-meta`"+` — two lines: `+"`**Trust Boundary:** <name from the brief>`"+` and `+"`**Data Flows:** DF## ids from the brief`"+`.
2. `+"`component-%s-t1`"+`, `+"`-t2`"+`, `+"`-t3`"+` — the tier tables (copy the header row from the guidance comment above each marker). A threat's tier comes from its Prerequisite: None -> Tier 1; Authenticated User or Internal Network -> Tier 2; Local Process or Host Compromise -> Tier 3. If a tier has no threats, replace its marker with `+"`*No Tier N threats identified for this component.*`"+` instead of a table.

Row rules: ID is a component-local `+"`T1`, `T2`…"+` (the harness renumbers file-globally afterwards — do not worry about uniqueness). Category is one of Spoofing, Tampering, Repudiation, Information Disclosure, Denial of Service, Elevation of Privilege. Consider each of the six categories for this component; write a row only where you can cite concrete evidence (`+"`path:line`"+` or a config key), otherwise omit it — never invent. Prerequisite must not be below the component's Min Prerequisite (see Exposure below). Severity is one of Critical, High, Medium, Low and must be consistent with the prerequisite (a Local Process prerequisite is rarely above Medium). Never mark a threat as accepted risk. Do NOT touch the summary marker or any marker outside this component — the harness fills the Summary table itself from your rows.

%s

%s

%s`,
		component, filepath.ToSlash(p.runDir), unitReadBudget, s, s,
		brief, noSelfVerifyInstruction, terseOutputInstruction)
}
