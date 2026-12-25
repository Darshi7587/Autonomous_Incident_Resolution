import logging
from datetime import datetime, timezone
from backend.agents.state import AgentWorkflowState
from backend.core.llm_client import llm_client

logger = logging.getLogger("nexus.agent.rca")


class RootCauseAnalysisAgent:
    """Agent 6: Evidence-Backed Root Cause Analysis (RCA) Agent"""
    def __init__(self):
        self.agent_id = "agent-6"
        self.name = "Root Cause Analysis Agent"

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        logger.info(f"[{self.name}] Synthesizing real telemetry, logs, traces, and deployments for RCA...")
        anomalies = state.get("anomaly_findings", [])
        logs = state.get("log_evidence", [])
        traces = state.get("trace_evidence", [])
        deployments = state.get("recent_deployments", [])
        blast_radius = state.get("blast_radius", [])
        dep_graph = state.get("dependency_graph", {})
        ranked_candidates = dep_graph.get("ranked_candidates", [])
        runbooks = state.get("matched_runbooks", [])
        affected = state.get("affected_resources", [])

        supporting_evidence = []

        if ranked_candidates:
            top = ranked_candidates[0]
            supporting_evidence.append({
                "type": "DEPENDENCY_GRAPH_RCA",
                "evidence": (
                    f"Top-ranked topological root cause '{top.get('component')}' "
                    f"(score={top.get('score')}): {'; '.join(top.get('reasons', []))}."
                )
            })

        for anom in anomalies:
            metric = anom.get("metric", "multivariate_vector")
            val = anom.get("value", anom.get("anomaly_score"))
            z_info = f" (Z-score={anom.get('z_score')})" if anom.get("z_score") is not None else ""
            contrib = anom.get("top_contributing_features")
            contrib_info = f" [top features: {', '.join(c['feature'] for c in contrib)}]" if contrib else ""
            supporting_evidence.append({
                "type": "TELEMETRY_ANOMALY",
                "evidence": f"Metric '{metric}' flagged via {anom.get('type')}: observed={val}{z_info}{contrib_info}."
            })

        for log in logs[:3]:
            supporting_evidence.append({
                "type": f"LOG_{log.get('source', 'STREAM').upper()}",
                "evidence": f"[{log.get('container', 'service')}] {str(log.get('line', ''))[:180]}"
            })

        for tr in traces:
            if int(tr.get("status_code", 200)) >= 500 or float(tr.get("duration_ms", 0)) > 500:
                supporting_evidence.append({
                    "type": "DISTRIBUTED_TRACE",
                    "evidence": f"Span {tr.get('operation')} returned HTTP {tr.get('status_code')} in {tr.get('duration_ms')}ms (trace_id={tr.get('trace_id')})."
                })

        for dep in deployments:
            if dep.get("restart_count", 0) > 0:
                supporting_evidence.append({
                    "type": "CONTAINER_RESTART_EVENT",
                    "evidence": f"Container '{dep.get('container')}' recorded {dep.get('restart_count')} restarts (state={dep.get('state')})."
                })

        # Also record current instantaneous host snapshot if no anomalies fired on re-investigation
        if not supporting_evidence and state.get("pre_remediation_metrics"):
            pm = state["pre_remediation_metrics"]
            supporting_evidence.append({
                "type": "LIVE_TELEMETRY_SNAPSHOT",
                "evidence": (
                    f"Observed live snapshot: CPU={pm.get('cpu')}%, Memory={pm.get('memory')}%, "
                    f"Disk={pm.get('disk')}%, P95 Latency={pm.get('latency_ms')}ms."
                )
            })

        # Try real LLM synthesis (Ollama / OpenAI) grounded strictly in supporting_evidence
        llm_res = await llm_client.synthesize_rca(
            incident_title=state.get("incident_title", "System Anomaly"),
            affected_resources=affected,
            supporting_evidence=supporting_evidence,
            matched_runbooks=runbooks,
            blast_radius=blast_radius
        )

        primary_resource = ranked_candidates[0]["component"] if ranked_candidates else (affected[0] if affected else "monitored host")
        if llm_res and llm_res.get("hypothesis"):
            hypothesis = llm_res["hypothesis"]
            model_used = llm_res["model"]
        else:
            model_used = "deterministic-evidence-synthesizer"
            if ranked_candidates and len(ranked_candidates) > 1 and supporting_evidence:
                top_cand = ranked_candidates[0]
                hypothesis = (
                    f"Dependency-aware RCA identifies '{top_cand.get('component')}' as the foundational root cause "
                    f"(score={top_cand.get('score')}; {'; '.join(top_cand.get('reasons', []))}) "
                    f"propagating impact across {len(blast_radius)} node(s). "
                    + (f"Matched runbook '{runbooks[0].get('title')}'. " if runbooks else "")
                )
            elif runbooks and supporting_evidence:
                top_rb = runbooks[0]
                hypothesis = (
                    f"Evidence indicates '{top_rb.get('title')}' impacting '{primary_resource}'. "
                    f"Corroborated by {len(supporting_evidence)} verified telemetry/log observations "
                    f"(primary signal: {supporting_evidence[0]['evidence']})."
                )
            elif supporting_evidence:
                hypothesis = (
                    f"Observed resource/service anomaly on '{primary_resource}' backed by "
                    f"{len(supporting_evidence)} verified evidence records: {supporting_evidence[0]['evidence']}"
                )
            else:
                hypothesis = f"Anomaly investigation triggered on '{primary_resource}' with no active error streams."

        impact = (
            f"Blast radius spans {len(blast_radius)} connected node(s): {', '.join(blast_radius[:6])}."
            if blast_radius else f"Localized to {primary_resource}."
        )
        # Confidence scales empirically with verified evidence count and RAG match
        rag_boost = 0.08 if runbooks else 0.0
        confidence = min(0.97, round(0.58 + (0.07 * min(5, len(supporting_evidence))) + rag_boost, 2))

        # Alternative hypotheses from topological ranking & specialist findings
        spec = state.get("specialist_findings") or {}
        alternatives = list(state.get("alternative_hypotheses") or [])
        for cand in ranked_candidates[1:3]:
            alternatives.append({
                "component": cand.get("component"),
                "score": cand.get("score"),
                "rationale": "; ".join(cand.get("reasons", [])) or "Secondary downstream/upstream candidate"
            })
        for db_issue in (spec.get("database", {}).get("issues") or [])[:2]:
            alternatives.append({
                "component": db_issue.get("database"),
                "score": 0.65,
                "rationale": db_issue.get("summary")
            })
        for net_issue in (spec.get("network", {}).get("issues") or [])[:2]:
            alternatives.append({
                "component": net_issue.get("target"),
                "score": 0.62,
                "rationale": net_issue.get("error") or f"Network/HTTP failure ({net_issue.get('kind')})"
            })
        if not alternatives:
            alternatives.append({
                "component": primary_resource,
                "score": confidence,
                "rationale": "Single-candidate observation; insufficient multi-component divergence for secondary hypotheses."
            })

        # 10-question structured RCA output (grounded strictly in observed state)
        structured_rca = {
            "what_happened": state.get("incident_title") or hypothesis,
            "affected_components": affected or [primary_resource],
            "started_at": state.get("detection_time"),
            "what_changed": (
                f"{len(deployments)} container/deployment event(s) detected: "
                + ", ".join(f"{d.get('container', d.get('service'))} ({d.get('state', d.get('change_type', 'changed'))})" for d in deployments[:3])
                if deployments else "No recent container or deployment changes recorded in local registry."
            ),
            "supporting_evidence": [ev["evidence"] for ev in supporting_evidence[:5]] or ["Insufficient telemetry collected yet."],
            "likely_root_cause": hypothesis,
            "cascade_impact": impact,
            "recommended_action": (
                runbooks[0].get("recommended_action")
                if runbooks else "Collect additional diagnostic telemetry or inspect resource logs before acting."
            ),
            "confidence_explanation": (
                f"{round(confidence * 100)}% grounded confidence derived from {len(supporting_evidence)} telemetry/log evidence item(s)"
                + (f" and RAG match '{runbooks[0].get('title')}'." if runbooks else ".")
            ),
            "verification_criteria": (
                runbooks[0].get("verification_criteria")
                if runbooks else "Observed metric returns inside dynamic baseline envelope for 30s with HTTP /health healthy."
            ),
            "specialist_summary": {
                "database_issues": len(spec.get("database", {}).get("issues", [])),
                "network_issues": len(spec.get("network", {}).get("issues", [])),
                "security_anomalies_15m": spec.get("security", {}).get("failed_auth_15m", 0)
            }
        }

        state["rca_hypothesis"] = hypothesis
        state["structured_rca"] = structured_rca
        state["alternative_hypotheses"] = alternatives[:5]
        state["supporting_evidence"] = supporting_evidence
        state["rca_confidence"] = confidence
        state["impact_assessment"] = impact
        state["llm_model_used"] = model_used
        state["status"] = "RCA_COMPLETED"

        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "RCA_FORMULATED",
            "tool_calls": ["evidence.synthesize", f"llm.{model_used}"],
            "summary": f"Generated RCA ({round(confidence * 100)}% confidence, {len(supporting_evidence)} real evidence items) via {model_used}."
        })
        return state
