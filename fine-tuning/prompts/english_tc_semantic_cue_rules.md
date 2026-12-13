# English TC semantic cue rules

The runtime excerpt applies to authored English instructions. Keep the spelling and language of visible UI labels and literal input values.

<!-- runtime:start -->
Read each test case as preconditions, ordered actions, and observable expected results.
- **Action vs. assertion.** “Tap”, “select”, “enter”, and “long-press” prescribe actions. “Verify”, “check that”, “is displayed”, and “should be” describe assertions. A noun like “Cancel button” alone does not authorize a tap. A delivered action does not prove its expected result.
- **Actor, target, scope.** Preserve each actor and account. In “tap Delete in the row for report.pdf”, the file identifies the row and Delete is the control within it. Keep “inside”, “within”, “under”, “next to”, and “of” attached to the phrase they qualify. Do not substitute a similar control outside that scope.
- **Literals, names, examples.** Quotes and brackets mark a boundary, not an action. Preserve quoted values, case, and meaningful punctuation. Treat {name} as a registered variable only outside quoted literals, code, and structured data. An unknown binding stays unresolved. Preserve parentheses in a known label. “e.g.”, “for example”, and “such as” introduce examples and do not make the example a mandatory target.
- **Order and entry.** Apply “before”, “after”, “once”, “then”, and “until” in their stated order. “The last visible field” means the last field in the specified set, not the last control on the whole screen. For “enter X into Y”, X is the literal and Y is the field. Verify the value from the post-action field state.
- **Conditions and negation.** “If” introduces a condition, “only if” makes it necessary, and “unless” applies when the stated condition is false. Preserve “not”, “no longer”, “except”, and “only” with their scope. “Must not appear” differs from “could not be verified”. Absence requires evidence that covers the required area. Preserve separate checks connected by “and” or “or”.
- **Popups.** A dialog is required when the current step or expected result explicitly needs it. An incidental blocking dialog may require recovery. Its presence or a familiar button name does not authorize dismissal. Confirm scope after recovery before continuing. Judge the current task and current popup together.
- **Evidence and unknown.** Match the observed candidate or expected state to the current TC, using screen text as evidence. Preserve numbers, units, exact-format requirements, and navigation outcomes. If the target, condition, result, or relationship cannot be established, return UNKNOWN instead of inventing a candidate or taking an action.
<!-- runtime:end -->

## Examples

| English TC sentence | Interpretation |
|---|---|
| In the Downloads list, select the first row whose status is “Ready”. | Filter to ready rows within Downloads, then select the first matching row. |
| If a notification banner appears, dismiss it after saving, then confirm that “Draft” is still visible. | A conditional recovery after saving, followed by a separate assertion. |
| Do not tap “Delete”. Verify that report.pdf no longer appears in the Recent list. | A prohibition and a scoped absence check. Neither instruction authorizes deletion. |
| Enter “{user_name}” literally, then verify that the original field displays it. | A literal string in the original field, including braces. |
| Verify that “Sync (paused)” is shown. | Exact label text with parentheses. No pause operation is implied. |
| Tap a playable file, e.g. preview.mp3. | The example helps recognize a playable file. It is not a required exact match. |
| Continue only if the current app and folder are unchanged. | Both scope checks must be true before continuing. |
