import logging
import networkx as nx
from typing import Dict, Any, List
from backend.database.session import SessionLocal
from backend.database.models import ServiceDependency, InfrastructureNode

logger = logging.getLogger("nexus.rca.graph_ranker")


class DependencyGraphRanker:
    """
    Dependency-Aware Root Cause Ranking Engine powered by NetworkX.
    Direction convention: upstream_service -> depends on -> downstream_service.
    When multiple correlated components exhibit anomalies (e.g., Frontend + API + Database),
    downstream foundational dependencies (leaves / sinks in the call graph) with active anomalies
    receive higher root-cause scores than upstream callers suffering cascading timeouts.
    """

    def build_graph_from_db(self) -> nx.DiGraph:
        g = nx.DiGraph()
        with SessionLocal() as db:
            for n in db.query(InfrastructureNode).all():
                g.add_node(n.name, node_type=n.node_type, status=n.status)
            for dep in db.query(ServiceDependency).all():
                g.add_edge(
                    dep.upstream_service,
                    dep.downstream_service,
                    dependency_type=dep.dependency_type,
                    is_critical=bool(dep.is_critical)
                )
        return g

    def rank_root_cause_candidates(
        self,
        affected_resources: List[str],
        anomaly_findings: List[Dict[str, Any]],
        log_evidence: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Compute blast radius and rank candidate root causes topologically + empirically.
        """
        g = self.build_graph_from_db()
        if not affected_resources:
            return {"blast_radius": [], "ranked_candidates": []}

        # Compute full impacted subgraph (all upstream callers + downstream dependencies)
        blast = set(affected_resources)
        for res in affected_resources:
            if res in g:
                blast.update(nx.ancestors(g, res))
                blast.update(nx.descendants(g, res))

        candidates = []
        for node in blast:
            score = 0.0
            reasons = []

            if node in affected_resources:
                score += 2.0
                reasons.append("Directly reported in anomaly trigger")

            # Count how many anomalous/impacted upstream services depend on this node
            if node in g:
                callers = set(nx.ancestors(g, node))
                impacted_callers = callers.intersection(affected_resources)
                if impacted_callers:
                    score += 2.5 * len(impacted_callers)
                    reasons.append(f"Root dependency for {len(impacted_callers)} impacted caller(s): {', '.join(sorted(impacted_callers))}")

                node_type = g.nodes[node].get("node_type", "service")
                if node_type in ("database", "host"):
                    score += 1.5
                    reasons.append(f"Foundational {node_type} tier")

                # Penalize nodes that have an anomalous downstream dependency (likely cascade victim)
                deps = set(nx.descendants(g, node))
                anomalous_deps = deps.intersection(affected_resources)
                if anomalous_deps:
                    score -= 1.0 * len(anomalous_deps)
                    reasons.append(f"Depends on failing downstream component(s): {', '.join(sorted(anomalous_deps))}")

            # Evidence match boost from logs
            log_hits = sum(1 for l in log_evidence if node.lower() in str(l.get("line", "")).lower() or node.lower() in str(l.get("container", "")).lower())
            if log_hits > 0:
                score += min(2.0, 0.5 * log_hits)
                reasons.append(f"Corroborated by {log_hits} error log entry(ies)")

            candidates.append({
                "component": node,
                "score": round(score, 2),
                "reasons": reasons or ["Topological neighbor in dependency graph"]
            })

        candidates.sort(key=lambda c: c["score"], reverse=True)
        return {
            "blast_radius": sorted(blast),
            "ranked_candidates": candidates,
            "alternative_hypotheses": candidates[1:4],
            "causal_caveat": "Topological rank combines dependency fan-in and log/anomaly evidence; correlation alone is not proven causation without temporal or controlled validation."
        }

    def simulate_failure_propagation(self, target_node: str) -> Dict[str, Any]:
        """
        Digital Twin failure-propagation & pre-remediation what-if impact analysis (Part 10 & 11).
        Computes upstream callers affected when target_node degrades without mutating production.
        """
        g = self.build_graph_from_db()
        if target_node not in g:
            return {
                "target": target_node,
                "exists_in_graph": False,
                "directly_affected": [],
                "cascading_upstream": [],
                "downstream_dependencies": [],
                "impact_pct": 0.0,
                "total_nodes": g.number_of_nodes()
            }
        upstream = sorted(nx.ancestors(g, target_node))
        downstream = sorted(nx.descendants(g, target_node))
        total = max(1, g.number_of_nodes())
        impacted = sorted(set(upstream) | {target_node})
        return {
            "target": target_node,
            "exists_in_graph": True,
            "directly_affected": [target_node],
            "cascading_upstream": upstream,
            "downstream_dependencies": downstream,
            "total_impacted_nodes": len(impacted),
            "total_nodes": total,
            "impact_pct": round((len(impacted) / total) * 100.0, 1)
        }


graph_ranker = DependencyGraphRanker()
