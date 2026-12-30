import { launch } from "../../../shared/pi/cli.mts";
import { runLoop } from "./loop.ts";

await launch("Pi · 手写循环", runLoop);
