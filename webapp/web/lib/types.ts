export type AgentKey = "planner" | "browser" | "analyst";
export type AgentStatus = "waiting" | "active" | "done";

export type ResearchEvent =
  | { type: "agent_status"; agent: AgentKey; status: AgentStatus }
  | { type: "plan"; text: string }
  | {
      type: "screenshot";
      data: string; // base64 JPEG
      url: string;
      title: string;
      num: number;
    }
  | { type: "heartbeat"; tick: number }
  | {
      type: "run_stats";
      n_steps: number;
      duration: number;
      success: boolean | null;
    }
  | { type: "done"; result: string; raw: string }
  | { type: "error"; text: string };

export interface ResearchSessionResponse {
  session_id: string;
}

export interface StaffChatResponse {
  reply: string;
}
