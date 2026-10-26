import { useIntent } from "../components/useIntent";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { vi, it, expect } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RuntimeComposer, RuntimeResult, Runtime } from "../pages/Runtime";
import type { RuntimeOutput } from "../api/runtime";
import { StudioApi } from "../api/client";
import { IdentityQueries } from "../components/IdentityQueries";
const { api } = vi.hoisted(() => ({
  api: {
    submitRuntime: vi.fn(),
    runtimeHistory: vi.fn(),
    runtimeDetail: vi.fn(),
  },
}));
vi.mock("../api/ApiContext", () => ({ useApi: () => api }));
const output: RuntimeOutput = {
  id: "receipt",
  status: "SUCCEEDED",
  answer: "<script>unsafe</script>",
  mode: "DIRECT_RESPONSE",
  missing_entities: [],
  evidence: [],
  provenance: [],
  calls: 2,
  execution_calls: 0,
  usage_tokens: 4,
  replans: 0,
  errors: [],
  assurance: "LOCAL_SIMULATED",
};
it.each([
  "RUNNING",
  "SUCCEEDED",
  "PARTIAL",
  "NEEDS_CLARIFICATION",
  "BLOCKED",
  "FAILED",
  "INTERRUPTED",
] as const)("renders reported %s and safe output", (status) => {
  render(<RuntimeResult result={{ ...output, status }} />);
  expect(screen.getByText(status)).toBeVisible();
  expect(screen.getByText("<script>unsafe</script>")).toBeVisible();
  expect(document.querySelector("script")).toBeNull();
});
it("retains exact key and body for uncertain response and reports no invented ID", async () => {
  let release!: (x: unknown) => void;
  api.submitRuntime
    .mockReturnValueOnce(
      new Promise((resolve) => {
        release = resolve;
      }),
    )
    .mockRejectedValueOnce(new TypeError("lost"))
    .mockResolvedValue({ httpStatus: 200, result: output });
  const done = vi.fn();
  render(<RuntimeComposer onDone={done} />);
  fireEvent.change(screen.getByLabelText("Query"), {
    target: { value: "Hello" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Submit request" }));
  expect(screen.getByRole("status")).toHaveTextContent(
    "A request ID is not available yet",
  );
  await act(async () => release(Promise.reject(new TypeError("lost"))));
  await screen.findByRole("button", { name: "Retry same intent" });
  const first = api.submitRuntime.mock.calls[0];
  fireEvent.click(screen.getByRole("button", { name: "Retry same intent" }));
  await screen.findByRole("button", { name: "Retry same intent" });
  expect(api.submitRuntime.mock.calls[1]).toEqual(first);
  fireEvent.click(screen.getByRole("button", { name: "Retry same intent" }));
  await waitFor(() => expect(done).toHaveBeenCalledWith("receipt"));
});
it("discards late submit completion after identity switches", async () => {
  let release!: (x: unknown) => void;
  api.submitRuntime.mockReturnValue(
    new Promise((r) => {
      release = r;
    }),
  );
  const done = vi.fn();
  const view = render(
    <IdentityQueries identity="one">
      <RuntimeComposer onDone={done} />
    </IdentityQueries>,
  );
  fireEvent.change(screen.getByLabelText("Query"), {
    target: { value: "private query" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Submit request" }));
  view.rerender(
    <IdentityQueries identity="two">
      <RuntimeComposer onDone={done} />
    </IdentityQueries>,
  );
  await act(async () => release({ httpStatus: 200, result: output }));
  expect(done).not.toHaveBeenCalled();
  expect(screen.getByLabelText("Query")).toHaveValue("");
});
it("does not poll without a request ID", async () => {
  api.runtimeHistory.mockResolvedValue({
    items: [],
    offset: 0,
    limit: 20,
    next_offset: null,
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <Runtime />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await screen.findByText("My requests");
  expect(api.runtimeDetail).not.toHaveBeenCalled();
});
it("preserves HTTP 202 and sends the supplied key", async () => {
  const mock = vi
    .spyOn(globalThis, "fetch")
    .mockResolvedValue(
      new Response(JSON.stringify({ ...output, status: "RUNNING" }), {
        status: 202,
      }),
    );
  const client = new StudioApi("http://test", () => "token");
  const response = await client.submitRuntime(
    { query: "Hello", environment: "PROD", entities: {} },
    "same-key",
  );
  expect(response.httpStatus).toBe(202);
  expect(mock).toHaveBeenCalledWith(
    "http://test/runtime/requests",
    expect.objectContaining({
      headers: expect.objectContaining({ "Idempotency-Key": "same-key" }),
    }),
  );
  mock.mockRestore();
});

it("rapid duplicate submission keeps the accepted intent key for recovery",async()=>{
 const send=vi.fn().mockRejectedValueOnce(new TypeError("lost")).mockResolvedValue(output);
 function Rapid(){const intent=useIntent<string,RuntimeOutput>(send,()=>{});return <><button onClick={()=>{intent.submit("same body");intent.submit("same body")}}>Rapid submit</button>{intent.uncertain&&<button onClick={intent.retry}>Recover rapid submit</button>}</>}
 render(<Rapid/>);fireEvent.click(screen.getByRole("button",{name:"Rapid submit"}));await screen.findByRole("button",{name:"Recover rapid submit"});fireEvent.click(screen.getByRole("button",{name:"Recover rapid submit"}));await waitFor(()=>expect(send).toHaveBeenCalledTimes(2));expect(send.mock.calls[0]).toEqual(send.mock.calls[1]);
});
