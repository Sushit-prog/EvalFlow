# Sample eval cases for the EvalFlow dogfood suite.
# Real suites import assertions from pytest-llm-sushit, e.g.
#   from pytest_llm_sushit import assert_llm_similar
# These plain tests exercise the pipeline without an LLM.


def test_system_prompt_present():
    prompt = open("prompts/system.txt", encoding="utf-8").read()
    assert "helpful assistant" in prompt


def test_system_prompt_concise():
    prompt = open("prompts/system.txt", encoding="utf-8").read()
    assert len(prompt) < 500
