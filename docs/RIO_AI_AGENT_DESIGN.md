# RIO Multi-Agent LangGraph Architecture & Design

## 1. Orchestration Graph (`backend/workflows/orchestrator.py`)
```
SupervisorAgent (agent-0)
  -> DiscoveryAgent (agent-1)
  -> MonitoringAgent (agent-2)
  -> AnomalyDetectionAgent (agent-3)
  -> LogIntelligenceAgent (agent-4)
  -> ServiceDependencyAgent (agent-8: NetworkX blast radius + causal alternatives)
  -> DeploymentAnalysisAgent (agent-9)
  -> CorrelationAgent (agent-5)
  -> KnowledgeRAGAgent (agent-7: ChromaDB it_runbooks)
  -> RootCauseAnalysisAgent (agent-6: grounded Ollama + deterministic synthesizer)
  -> SecurityRiskAgent (agent-10)
  -> RemediationPlanningAgent (agent-11)
  -> SimulationAgent (agent-14: pre-remediation what-if impact analysis)
  -> [Approval Gate] -> AutonomousExecutionAgent (agent-12) -> ValidationRecoveryAgent (agent-13)
```

## 2. Guarantees
- Every agent updates structured `AgentWorkflowState` and persists real `AgentExecution` duration, input/output summary, and tool calls to SQL.
- All execution actions go strictly through `ALLOWED_ACTIONS` (`restart_container`, `reload_service`, `clear_disk_cache`, `stop_stress_task`, `scale_container`, `reconnect_agent`, `ssh_safe_restart`, `ansible_playbook`) with pre-execution `SimulationAgent` checks and post-execution `ValidationRecoveryAgent` verification + `compensating_rollback()`.
- LLM inference is strictly optional/local via Ollama (`llama3.2`) with deterministic evidence synthesis fallback.
