from types import SimpleNamespace

from agent_trace.anthropic_wrap import wrap_anthropic
from agent_trace.openai_wrap import wrap_openai
from agent_trace.tracer import trace_context


class FakeUsage:
    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)


class FakeOpenAI:
    class chat:
        class completions:
            @staticmethod
            def create(**kwargs):
                return SimpleNamespace(
                    model=kwargs.get("model"),
                    usage=FakeUsage(
                        prompt_tokens=100,
                        completion_tokens=20,
                        prompt_tokens_details=FakeUsage(cached_tokens=40),
                    ),
                )


class FakeAnthropic:
    class messages:
        @staticmethod
        def create(**kwargs):
            return SimpleNamespace(
                model=kwargs.get("model"),
                usage=FakeUsage(
                    input_tokens=60,
                    output_tokens=15,
                    cache_read_input_tokens=50,
                    cache_creation_input_tokens=10,
                ),
            )


def test_openai_wrapper_records_span():
    client = wrap_openai(FakeOpenAI())
    with trace_context("oai") as tracer:
        client.chat.completions.create(model="gpt-4o-mini", messages=[])
        trace = tracer.to_trace()
    assert len(trace.llm_spans()) == 1
    s = trace.llm_spans()[0]
    assert s.tokens_in == 100
    assert s.tokens_out == 20
    assert s.cache_read_tokens == 40
    assert s.cost_usd > 0


def test_anthropic_wrapper_records_span():
    client = wrap_anthropic(FakeAnthropic())
    with trace_context("ant") as tracer:
        client.messages.create(model="claude-3-5-haiku-20241022", messages=[])
        trace = tracer.to_trace()
    s = trace.llm_spans()[0]
    assert s.tokens_in == 60 + 50 + 10
    assert s.cache_read_tokens == 50
    assert s.cache_write_tokens == 10
