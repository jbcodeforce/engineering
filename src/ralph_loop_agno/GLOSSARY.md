# ralph-loop

The implementation of the Ralph Loop with Agno as a prototype, so it can use skills in this repo

## Language

**Ralph loop**:
A loop that runs an agent against a target repository, one **Task** per **Iteration**, with state on disk and one commit per **Task**, verified by the repository's tests. The model only implements the **Task**; selection, bookkeeping and the end condition are plain code.

**Iteration**:
One pass of the **Ralph loop** in **Building mode**: pick one **Task**, run a fresh agent with no chat history, run the tests, then commit or reset.

**Plan**:
A prioritized markdown list of **Tasks** in the target repository, each with a status (pending, done, blocked) and a failure count.

**Task**:
One line of the **Plan**: a unit of work small enough for one **Iteration**.

**Planning mode**:
**Ralph loop** mode that compares the specifications with the code and writes the **Plan**, discarding any other change.

**Building mode**:
**Ralph loop** mode that repeats **Iterations** on the highest-priority pending **Task** until none is pending and the tests pass, or the iteration cap is reached.

**Stop reason**:
Why a **Ralph loop** run ended, as reported in the final output. The possible values are: the **Plan** was written, no **Task** is pending and the tests pass, no **Task** is pending but the tests fail, the iteration limit was reached, the owner stopped the run and the worktree was reset, the model changed code in **Planning mode** and everything was discarded, or **Planning mode** produced no usable **Plan**.

**Worktree**:
The separate git worktree, on its own branch, where the **Ralph loop** works so the owner's branch and working tree are never touched.

## Relationships

- A **Plan** holds many **Tasks**; each **Iteration** works on exactly one **Task**
- A **Ralph loop** runs in one mode (**Planning mode** or **Building mode**) inside one **Worktree**