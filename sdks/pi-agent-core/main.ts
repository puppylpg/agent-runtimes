import { launch } from "../../shared/pi/cli.mts";
import { runOrderAgent } from "./agent.ts";

await launch("Pi · Agent.prompt 内置循环", runOrderAgent);
