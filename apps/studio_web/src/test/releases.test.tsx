import {cleanup,fireEvent,render,screen,waitFor} from "@testing-library/react";
import {QueryClient,QueryClientProvider} from "@tanstack/react-query";
import {afterEach,beforeEach,expect,it,vi} from "vitest";
import {ReleasePanel} from "../components/ReleasePanel";
import type {Version} from "../api/types";
const api=vi.hoisted(()=>({releases:vi.fn(),rollout:vi.fn(),rolloutHistory:vi.fn(),releaseDetail:vi.fn(),changeRollout:vi.fn(),requestRelease:vi.fn(),cancelRelease:vi.fn()}));
vi.mock("../api/ApiContext",()=>({useApi:()=>api}));
const version:Version={id:"v",agent_id:"a",number:1,state:"PRODUCTION",frozen:true,content_format:"AGENT_MANIFEST",created_at:"2026-01-01"};
const clients:QueryClient[]=[];
function show(permissions:string[]) {const client=new QueryClient({defaultOptions:{queries:{retry:false}}});clients.push(client);render(<QueryClientProvider client={client}><ReleasePanel version={version} permissions={permissions}/></QueryClientProvider>);}
beforeEach(()=>{vi.resetAllMocks();api.releases.mockResolvedValue([{id:"ready",version_id:"v",environment:"DEV",desired:"READY",observed_state:"READY",assurance:"LOCAL_SIMULATED",eligible:true,blocker:null},{id:"blocked",version_id:"old",environment:"DEV",desired:"READY",observed_state:"READY",assurance:"LOCAL_SIMULATED",eligible:false,blocker:"RELEASE_CONTEXT_INELIGIBLE"}]);api.rollout.mockImplementation((_agent:string,environment:string)=>Promise.resolve({id:environment,generation:4,environment,primary_id:"primary",candidate_id:"candidate",action:"CANARY",allocation:10,eligible_primary:false}));api.rolloutHistory.mockResolvedValue([]);});
afterEach(()=>{cleanup();clients.splice(0).forEach(c=>c.clear());});
it("shows desired and observed states, zero-exposure boundary and safe blockers",async()=>{show(["release.read"]);expect(await screen.findByText("Blocked: RELEASE_CONTEXT_INELIGIBLE")).toBeVisible();expect(screen.getAllByText("No eligible route")).toHaveLength(4);expect(screen.getAllByText("CANARY (10%)")).toHaveLength(4);expect(screen.queryByText("Request immutable release")).not.toBeInTheDocument();expect(screen.queryByRole("button",{name:"Apply rollout action"})).not.toBeInTheDocument();});
it("does not request release records without permission",()=>{show([]);expect(api.releases).not.toHaveBeenCalled();expect(api.rollout).not.toHaveBeenCalled();});
it("uses the observed environment generation for an explicit pause",async()=>{api.changeRollout.mockResolvedValue({generation:5});show(["release.read","release.manage"]);const button=await screen.findByRole("button",{name:"Apply rollout action"});await waitFor(()=>expect(button).toBeEnabled());fireEvent.change(screen.getByLabelText("Explicit rollout action"),{target:{value:"PAUSE"}});fireEvent.click(button);await waitFor(()=>expect(api.changeRollout).toHaveBeenCalledWith("a","DEV","PAUSE",4,undefined));});
it("keeps rollback controls behind permission",async()=>{show(["release.read","release.manage"]);await screen.findByText("Blocked: RELEASE_CONTEXT_INELIGIBLE");expect(screen.queryByRole("option",{name:"ROLLBACK"})).not.toBeInTheDocument();});
