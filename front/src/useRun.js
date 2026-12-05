import { useCallback, useEffect, useReducer, useRef } from "react";
import { startRun, approve as approveApi } from "./source.js";

const initial = {
  runId: null,
  scenario: null,
  incident: null,
  plan: [],
  currentStep: 0,
  feed: [], // tool_call et agent_message, dans l'ordre
  decision: null,
  finished: null,
  approved: false,
  running: false,
};

function reducer(state, action) {
  if (action.type === "reset") return { ...initial, scenario: action.scenario, running: true };
  if (action.type === "approved") return { ...state, approved: true };
  if (action.type === "restore") return { ...initial, ...action.state };
  const ev = action.event;
  switch (ev.type) {
    case "run_started":
      return { ...state, runId: ev.run_id, incident: ev.data.incident };
    case "plan":
      return { ...state, plan: ev.data.steps };
    case "step_started":
      return { ...state, currentStep: Math.max(state.currentStep, ev.data.n) };
    case "tool_call":
    case "agent_message":
      return { ...state, feed: [...state.feed, ev] };
    case "decision":
      return { ...state, decision: ev.data.decision };
    case "run_finished":
      return { ...state, finished: ev.data, running: false, currentStep: state.plan.length };
    default:
      return state;
  }
}

const KEY = "sentinelle:last-run";

export function useRun() {
  const [state, dispatch] = useReducer(reducer, initial);
  const stop = useRef(() => {});

  // Mémorise le dernier run pour la page mobile (même navigateur, en maquette).
  useEffect(() => {
    if (state.decision && state.runId) {
      try {
        localStorage.setItem(KEY, JSON.stringify({ runId: state.runId, decision: state.decision, incident: state.incident }));
      } catch {}
    }
  }, [state.decision, state.runId, state.incident]);

  const start = useCallback((scenario) => {
    stop.current();
    dispatch({ type: "reset", scenario });
    stop.current = startRun(scenario, (event) => dispatch({ event }));
  }, []);

  const approve = useCallback(async () => {
    await approveApi(state.runId);
    dispatch({ type: "approved" });
  }, [state.runId]);

  useEffect(() => () => stop.current(), []);

  return { state, start, approve };
}

export function lastRun() {
  try {
    return JSON.parse(localStorage.getItem(KEY));
  } catch {
    return null;
  }
}
