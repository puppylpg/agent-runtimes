import { launch } from "../../shared/pi/cli.mts";
import { runOrderAgent } from "./agent.ts";

await launch("Pi · 进程内 AgentSession", runOrderAgent);
