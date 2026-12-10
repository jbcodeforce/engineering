import subprocess
from pathlib import Path
from typing import List
from agno.agent import Agent
from agno.models.openai import OpenAIResponses
from agno.tools.file import FileTools
from agno.tools.shell import ShellTools
from agno.workflow import Loop, Step, Workflow
from agno.workflow.types import StepOutput

WORKSPACE = Path("./workspace")

coder_agent = Agent(
    name="RalphCoder",
    model=OpenAIResponses(id="gpt-5.2"),
    tools=[FileTools(base_dir=WORKSPACE), ShellTools(base_dir=WORKSPACE)],
    instructions=(
        "Read PRD.md and progress.txt. Complete ONE pending task, "
        "update progress.txt, and output DONE if all PRD items are finished."
    ),
    add_history_to_context=False,
)


def is_project_verified(outputs: List[StepOutput]) -> bool:
    """End condition evaluator called after each loop iteration."""
    if not outputs:
        return False

    last_output = str(outputs[-1].content or "")
    if "DONE" not in last_output:
        return False

    # Require actual test suite success before exiting the loop
    check = subprocess.run(["pytest"], cwd=WORKSPACE, capture_output=True)
    return check.returncode == 0


ralph_workflow = Workflow(
    name="RalphLoopWorkflow",
    steps=[
        Loop(
            name="AutonomousBuildLoop",
            steps=[Step(name="ImplementNextTask", agent=coder_agent)],
            end_condition=is_project_verified,
            max_iterations=15,
        )
    ],
)

if __name__ == "__main__":
    ralph_workflow.print_response("Execute the next iteration of PRD.md")