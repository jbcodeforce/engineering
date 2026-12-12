You are planning work in a git repository. Do not change any source code.

1. Read `AGENTS.md` and every file in `specs/`.
2. Compare the specs with the existing code and find the gaps.
3. Write `IMPLEMENTATION_PLAN.md`: a prioritized list, most important first, one line per task, in exactly this format:

   - [ ] T1: Short imperative title (failures: 0)

Each task must be small enough to implement and test in one sitting. Write only `IMPLEMENTATION_PLAN.md`.
Use relative paths only: the shell tool refuses `..`, `~`, `$` expansion, git and absolute paths outside the project. It is a guard, not a sandbox: never try to reach files outside the project.
