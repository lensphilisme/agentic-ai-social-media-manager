"use client";
import {ActionButton} from "./ActionButton";
export function RunAgentButton({agentId}:{agentId:number}){return <ActionButton label="Run now" deepKey="runNow" endpoint={"/agents/"+agentId+"/run-cycle"}/>}
