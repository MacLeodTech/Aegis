# Local model and TUI review: Qwen3.5 9B and Qwen4 35B

Written 2026-12-25 against `main` at `a2adc82`. A working document: delete or fold into
[local-model-tuning.md](local-model-tuning.md) once the fixes land.

## Summary

- The 9B (`aegis-qwen35-9b`) is already in decent shape: [local-model-tuning.md](local-model-tuning.md)
  records 10.7/12 on the security triage task.
- Qwen4 is untested and needs three fixes before it is likely to work well.
- There is no Qwen4 9B. The only open-weight Qwen4 so far is 35B-A3B.

**Not tested:** neither model was run live. The TUI was driven against a fake Ollama server, and
the parser defects were reproduced with a temporary unit test.

**Not reviewed:** daemon, security scanners, sandbox, permission classifier, web UI.

**Test suite:** `go vet ./... && go test ./...` had not finished when this was written (the
`internal/mcp` package was still running after six minutes). Run it before starting.

## Model facts

| | Qwen3.5 9B | Qwen4 35B-A3B |
|---|---|---|
| Ollama tag | `qwen3.5:9b` | `qwen4:35b-a3b` |
| Download | 6.6 GB | 37 GB |
| Context | 256K | 1M |
| Tool call format | parsed by Ollama | XML: `<function=…><parameter=…>` |
| Thinking | on / off | off, low, high (default), xhigh |

Qwen4 sampling from its model card: thinking on `temperature 1.0, top_p 0.95, top_k 20`;
thinking off `temperature 0.7, top_p 0.8, top_k 20, presence_penalty 1.5`. The `temperature 0.2`
advice in the tuning doc was written for Qwen3, so don't copy that Modelfile across.

## Running it on an Apple M3 Pro with 36 GB

The download is larger than memory. A third-party guide says a 4-bit build runs in 21–25 GB with
the n-gram table left on disk; this is **not verified**, so check it first.

```bash
ollama --version            # update first; Qwen4 needs a recent release
ollama pull qwen4:35b-a3b
ollama run qwen4:35b-a3b "hello" --verbose
ollama ps                   # want 100% GPU; note the resident size
```

Then pin the model in `~/.config/aegis/config.yaml`:

```yaml
provider:
  default: ollama
  model: "qwen4:35b-a3b"    # pin it: "auto" is likely to skip it, see below
  context_window: 32768     # raise only while `ollama ps` stays 100% GPU
```

Why pin it: without `provider.vram_budget_gb`, auto-selection caps weights at 75% of system RAM
(`internal/modelpick/modelpick.go:211`), about 27 GB here, and compares the 37 GB file size
against it.

Then run `aegis doctor` for tool-calling conformance, and the graded task for a baseline
**before** changing any code:

```bash
AEGIS_EVAL_MODEL=qwen4:35b-a3b \
  go test -tags live_workflow -count=1 -timeout 60m ./internal/eval/ -run 'TestLiveWorkflow$/SecurityTriage' -v
```

This tier needs `num_ctx` pinned in a Modelfile. Build one with only
`FROM qwen4:35b-a3b` and `PARAMETER num_ctx 32768`, and use that name above.

## Fixes, in order

Every fix gets a regression test that fails without it.

### 1. Replay the model's reasoning between turns

The Ollama adapter streams `thinking` to the UI but never sends it back: `wireMessage`
(`internal/provider/ollama/ollama.go:357`) has no field for it, and the decoder emits only
`EventThinkingDelta`, so no `ThinkingBlock` is stored. Captured requests confirm it. Qwen4's
model card expects reasoning to be preserved across agent turns.

- Accumulate deltas in the decoder and emit one `EventThinking` block.
- Send it as `thinking` on assistant messages in `translate`.
- Trim old reasoning so it does not fill a 32K window; check compaction and token estimates.
- Verify live that Ollama's Qwen4 renderer uses the field.

### 2. Repair the XML tool-call salvage

`internal/provider/prosetoolcall.go`. This path runs only when Ollama fails to parse a call
itself. All three reproduced:

| Defect | Result |
|---|---|
| Parameters are always strings (`parseFunctionXML`, line 318) | `limit` arrives as `"100"`; `parseArgs` rejects it. Argument-shape repair does not coerce types. |
| Only the first match is taken (`salvageToolCall`, line 221) | A second call in the same reply stays in the text and never runs. |
| Non-greedy `</parameter>` match (line 299) | Content containing `</parameter>` is **silently cut off**, so `write_file` would save partial content. |

- Coerce values using the tool's JSON schema.
- Salvage every call in the reply.
- Anchor the closing tag to the next `<parameter=` or `</function>`, and refuse ambiguous bodies.
- `internal/toolshim` accepts only JSON; consider accepting the XML form too.

### 3. Pass thinking levels through to Ollama

`Think` is a `*bool`, and `provider.reasoning_effort` is ignored by the Ollama adapter. Ollama
accepts level strings for Qwen4. Send the string when set, and keep `false` for guard and
compaction calls.

### Smaller items

- Add `qwen4` to `thinkingMarkers` (`internal/modelpick/modelpick.go:122`) and Qwen3.5 and Qwen4
  to `internal/modelcatalog`.
- The output guard defaults to **on** in code (`internal/config/config.go`), while the generated
  config turns it off. A config without that line pays an extra model call per answer.
- The local profile sends 27 tools, about 18,000 characters of definitions. For the 9B, try
  deferring the task, todo and skill-saving tools and compare triage scores.
- Check the context-window fit for Qwen4 (`internal/ollamainfo/kvfit.go`): its n-gram table may be
  counted as GPU weights.

## TUI

### Problems seen

| Problem | Cause or note |
|---|---|
| Empty input box draws a double, clipped border | Bubbles v2.2.1 applies `Base` in both `placeholderView` and `View`. Draw the border in Aegis around `ta.View()` and leave `Base` unbordered (`internal/tui/tui.go:675`, `:864`, `:870`). |
| After narrowing the window, an earlier table stays at the old width | It wraps into broken lines. |
| Approval dialog mentions the sandbox twice | "Allow always (once only…)" also contradicts itself. |
| Status bar shows a bare `2ms` | It is connection latency, unlabelled. |

Fix the input border first: it is what every user sees on launch.

### Design direction (proposal, not agreed)

The current look is largely the stock Charm style (purple, `:::` gutter). What sets Aegis apart is
that every action passes a permission gate, so make that the one memorable element: a left rail
showing what each step was allowed to do.

```
 ┃ read   main.go                         allowed
 ┃ write  main.go  +4 −1                  allowed
 ╋ run    go build ./... && rm -rf dist   waiting for you
                                          y once · n deny · f say why
 ───────────────────────────────────────────────────────
 ❯ Message Aegis
 build mode · qwen3.5 9B · context 13%
```

| Colour | Hex | Use |
|---|---|---|
| Bronze | `#C8944A` | brand, build mode |
| Verdigris | `#4FA89A` | allowed, plan mode |
| Oxide | `#D9624C` | denied, auto mode |
| Steel | `#8A94A6` | secondary text |

The background stays the terminal's own. Approvals appear inline on the rail instead of covering
the transcript, and prose is capped near 80 columns. Light themes need their own darker values.

## Sources

- [Qwen4-35B-A3B model card](https://huggingface.co/Qwen/Qwen4-35B-A3B) and
  [chat template](https://huggingface.co/Qwen/Qwen4-35B-A3B/blob/main/tokenizer-compat/chat_template.jinja)
- [Ollama qwen4 tags](https://ollama.com/library/qwen4/tags), [Ollama qwen3.5](https://ollama.com/library/qwen3.5)
- [Third-party Ollama setup guide](https://atomicagent.io/blog/qwen-4-35b-a3b-ollama/) (memory figures)
