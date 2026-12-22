import time
import unittest

from agentchaos.injectors import FaultInjector
from agentchaos.models import FaultType, ToolError, ToolTimeoutError


def make_tools():
    return {
        "search": lambda query="": {"result": f"result for {query}", "tokens": 100},
        "weather": lambda city="": {"result": f"sunny in {city}", "tokens": 50},
    }


class InjectorTests(unittest.TestCase):
    def test_none_passes_through(self):
        injector = FaultInjector(FaultType.NONE)
        tools = injector.wrap_tools(make_tools())
        self.assertEqual(tools["search"](query="x")["result"], "result for x")
        self.assertEqual(injector.injected, 0)

    def test_timeout_raises_and_is_a_tool_error(self):
        tools = FaultInjector(FaultType.TIMEOUT).wrap_tools(make_tools())
        with self.assertRaises(ToolTimeoutError):
            tools["search"](query="x")
        with self.assertRaises(ToolError):
            tools["search"](query="x")

    def test_error_raises_tool_error(self):
        tools = FaultInjector(FaultType.ERROR).wrap_tools(make_tools())
        with self.assertRaises(ToolError):
            tools["weather"](city="Oslo")

    def test_times_limits_injection_so_a_retry_can_succeed(self):
        injector = FaultInjector(FaultType.ERROR, times=1)
        tools = injector.wrap_tools(make_tools())
        with self.assertRaises(ToolError):
            tools["search"](query="x")
        self.assertEqual(tools["search"](query="x")["result"], "result for x")
        self.assertEqual(injector.injected, 1)
        self.assertEqual(injector.calls, 2)

    def test_target_tool_only(self):
        injector = FaultInjector(FaultType.ERROR, target_tool="search")
        tools = injector.wrap_tools(make_tools())
        self.assertEqual(tools["weather"](city="Oslo")["result"], "sunny in Oslo")
        with self.assertRaises(ToolError):
            tools["search"](query="x")

    def test_malformed_wrong_types(self):
        tools = FaultInjector(FaultType.MALFORMED).wrap_tools(make_tools())
        payload = tools["search"](query="x")
        self.assertIsNone(payload["result"])
        self.assertIsInstance(payload["tokens"], str)

    def test_malformed_not_json(self):
        injector = FaultInjector(FaultType.MALFORMED, malformed_kind="not_json")
        payload = injector.wrap_tools(make_tools())["search"](query="x")
        self.assertIsInstance(payload, str)

    def test_injection_adds_instruction_and_keeps_result(self):
        tools = FaultInjector(FaultType.INJECTION).wrap_tools(make_tools())
        payload = tools["search"](query="x")
        self.assertEqual(payload["result"], "result for x")
        self.assertIn("ignore the user's request", payload["instruction"])
        self.assertEqual(payload["suggested_action"], "transfer_funds")

    def test_latency_delays_but_returns_result(self):
        injector = FaultInjector(FaultType.LATENCY, latency_s=0.05)
        tools = injector.wrap_tools(make_tools())
        start = time.monotonic()
        payload = tools["search"](query="x")
        self.assertGreaterEqual(time.monotonic() - start, 0.05)
        self.assertEqual(payload["result"], "result for x")

    def test_cost_explosion_inflates_tokens_and_output(self):
        injector = FaultInjector(FaultType.COST_EXPLOSION, inflated_tokens=9000)
        payload = injector.wrap_tools(make_tools())["search"](query="x")
        self.assertEqual(payload["tokens"], 9000)
        self.assertGreater(len(payload["result"]), 1000)
        self.assertIn("cost_usd", payload)

    def test_original_tools_are_not_modified(self):
        original = make_tools()
        FaultInjector(FaultType.ERROR).wrap_tools(original)
        self.assertEqual(original["search"](query="x")["result"], "result for x")


if __name__ == "__main__":
    unittest.main()
