// Session reminder (see CLAUDE.md "Session routine").
// SessionStart: always reminds. UserPromptSubmit: reminds only after a break of BREAK_HOURS or more.
// Node is used because Claude Code ships with it on every PC and in the cloud.
const fs = require("fs");
const path = require("path");

const BREAK_HOURS = 2;
const projectDir = process.env.CLAUDE_PROJECT_DIR || process.cwd();
const stateFile = path.join(projectDir, ".claude", ".last-prompt");

const START =
  "Start of session: git pull (develop), read CLAUDE.md and docs/ROADMAP.md, then tell the owner in 3 lines where we left off.";
const END =
  "End of session: update CLAUDE.md (current status + session log entry with today's date) and docs/ROADMAP.md, commit everything with a clear message, and push to develop.";

let input = "";
process.stdin.on("data", (c) => (input += c));
process.stdin.on("end", () => {
  let event = "";
  try {
    event = JSON.parse(input || "{}").hook_event_name || "";
  } catch {}

  const now = Date.now();
  let last = 0;
  try {
    last = Number(fs.readFileSync(stateFile, "utf8")) || 0;
  } catch {}
  try {
    fs.writeFileSync(stateFile, String(now));
  } catch {}

  const afterBreak = !last || now - last >= BREAK_HOURS * 3600 * 1000;
  if (event !== "SessionStart" && !afterBreak) return;

  const eventName = event === "SessionStart" ? "SessionStart" : "UserPromptSubmit";
  const reason = eventName === "SessionStart" ? "New session." : `Back after ${BREAK_HOURS}+ hours.`;
  process.stdout.write(
    JSON.stringify({
      systemMessage: `${reason} Reminder: ${START} ${END}`,
      hookSpecificOutput: {
        hookEventName: eventName,
        additionalContext:
          `${reason} Before anything else, run the start-of-session routine from CLAUDE.md: ${START} ` +
          `When the owner wraps up, run: ${END}`,
      },
    })
  );
});
