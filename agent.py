"""
agent.py — LangGraph agent definition
Graph flow: plan ──► execute ──► (loop) ──► generate ──► END
"""

import json
import time
from typing import List, Optional, Literal, TypedDict

from langgraph.graph import StateGraph, END
from langchain_core.messages import HumanMessage, SystemMessage

from browser import BrowserManager

_JSON_RULE = (
    "\n\nCRITICAL: Your entire response must be valid JSON only. "
    "No backticks, no markdown fences, no explanation before or after the JSON."
)

# ── State ─────────────────────────────────────────────────────────────────────

class AgentState(TypedDict):
    url: str
    goal: str
    plan: List[str]
    step_index: int
    observations: List[str]
    actions_taken: List[str]
    generated_tests: str
    error: Optional[str]


# ── Retry wrapper ─────────────────────────────────────────────────────────────

def llm_invoke_with_retry(llm, messages, log, max_retries: int = 5):
    """
    Call llm.invoke with automatic retry on 429 rate limit errors.
    Waits for the retry delay specified in the error message before retrying.
    """
    for attempt in range(max_retries):
        try:
            return llm.invoke(messages)
        except Exception as e:
            err = str(e)
            if "429" in err or "RESOURCE_EXHAUSTED" in err:
                # Parse retry delay from error message if available
                wait = 30
                try:
                    import re
                    match = re.search(r"retryDelay.*?(\d+)s", err)
                    if match:
                        wait = int(match.group(1)) + 2
                except Exception:
                    pass
                if attempt < max_retries - 1:
                    log(f"   ⏳ Rate limit hit — waiting {wait}s before retry ({attempt + 1}/{max_retries})...")
                    time.sleep(wait)
                else:
                    raise
            else:
                raise
    raise RuntimeError("Max retries exceeded")


# ── Graph builder ─────────────────────────────────────────────────────────────

def build_graph(llm, browser: BrowserManager, log_cb=None):

    def log(msg: str):
        if log_cb:
            log_cb(msg)

    # ── Node 1: Plan ──────────────────────────────────────────────────────────

    def plan_node(state: AgentState) -> AgentState:
        log("🧠  Analysing goal and building test plan...")

        response = llm_invoke_with_retry(llm, [
            SystemMessage(content=(
                "You are a senior QA automation engineer.\n"
                "Given a URL and a test goal, produce a JSON array of EXACTLY 4 to 5 steps. No more.\n"
                "Each step is a short, single action or assertion string.\n"
                "Cover only ONE scenario — do not add extra scenarios.\n"
                "Good examples:\n"
                "  'Navigate to https://www.saucedemo.com'\n"
                "  'Enter username standard_user into the username field'\n"
                "  'Enter password secret_sauce into the password field'\n"
                "  'Click the Login button'\n"
                "  'Assert the text Products is visible on the page'\n"
                "Return ONLY a valid JSON array of strings. Maximum 5 items."
                + _JSON_RULE
            )),
            HumanMessage(content=f"URL: {state['url']}\nGoal: {state['goal']}")
        ], log)

        raw = response.content.strip()
        if raw.startswith("```"):
            parts = raw.split("```")
            raw = parts[1].lstrip("json").strip() if len(parts) > 1 else raw

        try:
            plan = json.loads(raw)
            if not isinstance(plan, list):
                raise ValueError("Not a list")
            # Hard cap — never allow more than 5 steps
            plan = plan[:5]
        except Exception:
            plan = [
                f"Navigate to {state['url']}",
                state["goal"],
                "Verify the expected result is visible on the page",
            ]

        log(f"📋  Plan ready — {len(plan)} step(s):")
        for i, step in enumerate(plan, 1):
            log(f"   {i}. {step}")

        return {
            **state,
            "plan": plan,
            "step_index": 0,
            "observations": [],
            "actions_taken": [],
            "error": None,
        }

    # ── Node 2: Execute ───────────────────────────────────────────────────────

    def execute_node(state: AgentState) -> AgentState:
        step = state["plan"][state["step_index"]]
        log(f"\n▶  Step {state['step_index'] + 1}/{len(state['plan'])}: {step}")

        try:
            page_content = browser.get_content()
        except Exception:
            page_content = "No page loaded yet."

        recent_actions = state["actions_taken"][-3:] if state["actions_taken"] else []

        response = llm_invoke_with_retry(llm, [
            SystemMessage(content=(
                "You are a browser automation agent controlling a real Playwright browser.\n"
                "Given the current page state and a test step, decide ONE action.\n\n"
                "Return a JSON object with exactly these keys:\n"
                "{\n"
                '  "action":      "navigate" | "click" | "fill" | "check_text" | "observe",\n'
                '  "target":      "<CSS selector, visible text, placeholder, or URL>",\n'
                '  "value":       "<only required for fill actions, otherwise empty string>",\n'
                '  "observation": "<one sentence describing what you see on the page>"\n'
                "}\n\n"
                "Rules:\n"
                "- navigate: go to a URL. Set target to the full URL.\n"
                "- click: buttons, links. Set target to visible text or element id.\n"
                "- fill: type into inputs. Set target to field id, name, or placeholder.\n"
                "- check_text: assert text is visible. Set target to the text to check.\n"
                "- observe: step already done or just needs noting.\n"
                "- value is only needed for fill — empty string otherwise."
                + _JSON_RULE
            )),
            HumanMessage(content=(
                f"Step to execute: {step}\n\n"
                f"Current page:\n{page_content[:2_500]}\n\n"
                f"Recent actions: {json.dumps(recent_actions)}"
            ))
        ], log)

        raw = response.content.strip()
        if raw.startswith("```"):
            parts = raw.split("```")
            raw = parts[1].lstrip("json").strip() if len(parts) > 1 else raw

        try:
            action_data = json.loads(raw)
        except Exception:
            action_data = {"action": "observe", "target": "", "value": "",
                           "observation": "Could not parse LLM action."}

        action = action_data.get("action", "observe")
        target = action_data.get("target", "")
        value  = action_data.get("value", "")

        if action == "navigate":
            result = browser.navigate(target)
        elif action == "click":
            result = browser.click(target)
        elif action == "fill":
            result = browser.fill(target, value)
        elif action == "check_text":
            result = browser.check_text(target)
        else:
            result = f"Observed: {action_data.get('observation', '')}"

        log(f"   → {action}({target}{', ' + value if value else ''}) : {result}")

        return {
            **state,
            "step_index": state["step_index"] + 1,
            "observations": state["observations"] + [
                f"Step '{step}' | {action}({target}) → {result}"
            ],
            "actions_taken": state["actions_taken"] + [f"{action}({target})"],
        }

    # ── Node 3: Generate ──────────────────────────────────────────────────────

    def generate_node(state: AgentState) -> AgentState:
        log("\n✍️   Generating pytest test file...")

        response = llm_invoke_with_retry(llm, [
            SystemMessage(content=(
                "You are an expert Python test automation engineer.\n"
                "Write a complete, runnable pytest + Playwright (sync API) test file.\n\n"
                "Requirements:\n"
                "- Use the Page Object Model: one class per page with methods for each action.\n"
                "- Use a self-contained pytest fixture that uses sync_playwright() directly.\n"
                "- The fixture must NOT call another fixture named 'page' — it must create its own browser.\n"
                "- Include at least one test function.\n"
                "- Add meaningful assertions using Playwright's expect() API.\n"
                "- Add docstrings to classes and test functions.\n"
                "- Include all necessary imports at the top.\n"
                "Return ONLY valid Python code — no markdown fences, no explanation."
            )),
            HumanMessage(content=(
                f"URL tested: {state['url']}\n"
                f"Goal: {state['goal']}\n\n"
                f"Steps executed:\n{json.dumps(state['plan'], indent=2)}\n\n"
                f"Agent observations:\n" + "\n".join(state["observations"])
            ))
        ], log)

        code = response.content.strip()
        if code.startswith("```"):
            parts = code.split("```")
            code = parts[1].lstrip("python").strip() if len(parts) > 1 else code

        log("✅  Test file generated successfully!")
        return {**state, "generated_tests": code}

    # ── Conditional edge ──────────────────────────────────────────────────────

    def should_continue(state: AgentState) -> Literal["execute", "generate"]:
        return "generate" if state["step_index"] >= len(state["plan"]) else "execute"

    # ── Assemble graph ────────────────────────────────────────────────────────

    builder = StateGraph(AgentState)
    builder.add_node("plan",     plan_node)
    builder.add_node("execute",  execute_node)
    builder.add_node("generate", generate_node)

    builder.set_entry_point("plan")
    builder.add_edge("plan", "execute")
    builder.add_conditional_edges(
        "execute", should_continue,
        {"execute": "execute", "generate": "generate"},
    )
    builder.add_edge("generate", END)

    return builder.compile()