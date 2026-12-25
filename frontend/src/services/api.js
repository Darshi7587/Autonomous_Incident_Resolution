import axios from 'axios';

const API_BASE = '/api';

export const api = axios.create({
  baseURL: API_BASE,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 20000,
});

// Attach JWT Bearer token automatically when present
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('nexus_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export const nexusApi = {
  // Authentication & RBAC
  login: (username, password) => api.post('/auth/login', { username, password }),
  getProfile: () => api.get('/auth/me'),

  // Command Center Overview
  getOverview: () => api.get('/overview/'),

  // Live Infrastructure & Real Host Telemetry
  getNodes: () => api.get('/infrastructure/nodes'),
  getHostLive: () => api.get('/infrastructure/host/live'),
  getMetricsHistory: (limit = 60) => api.get('/infrastructure/metrics/history', { params: { limit } }),
  getContainers: () => api.get('/infrastructure/containers'),
  getContainerStats: (id) => api.get(`/infrastructure/containers/${id}/stats`),
  restartContainer: (id) => api.post(`/infrastructure/containers/${id}/restart`),
  getLiveMetrics: () => api.get('/infrastructure/metrics/live'),
  getEndpoints: () => api.get('/infrastructure/endpoints'),
  addEndpoint: (name, url) => api.post('/infrastructure/endpoints', { name, url }),
  deleteEndpoint: (id) => api.delete(`/infrastructure/endpoints/${id}`),
  getKubernetesPods: (namespace = 'default') => api.get('/infrastructure/kubernetes/pods', { params: { namespace } }),

  // Incidents
  getIncidents: (params) => api.get('/incidents/', { params }),
  getIncident: (id) => api.get(`/incidents/${id}`),
  triggerInvestigation: (id) => api.post(`/incidents/trigger-investigation/${id}`),
  simulateIncident: (params) => api.post('/incidents/simulate', null, { params }),
  getChaosScenarios: () => api.get('/incidents/chaos/scenarios'),

  // AI Agent Control Center
  getAgents: () => api.get('/agents/'),

  // Service Topology & Digital Twin
  getTopology: () => api.get('/topology/'),
  inspectTopologyNode: (nodeName) => api.get(`/topology/node/${encodeURIComponent(nodeName)}`),
  simulateDigitalTwinFailure: (nodeName) => api.get(`/topology/simulate-failure/${encodeURIComponent(nodeName)}`),
  discoverDynamicTopology: () => api.post('/topology/discover-dynamic'),
  addDependency: (upstream_service, downstream_service, dependency_type = 'HTTP_API', is_critical = true) =>
    api.post('/topology/dependencies', { upstream_service, downstream_service, dependency_type, is_critical }),

  // Remediation & Approvals
  getPlans: (status = 'ALL') => api.get('/remediation/plans', { params: { status } }),
  approvePlan: (planId, approvedBy, comments) =>
    api.post(`/remediation/approve/${planId}`, { approved_by: approvedBy, comments }),
  rejectPlan: (planId, rejectedBy, reason) =>
    api.post(`/remediation/reject/${planId}`, { rejected_by: rejectedBy, reason }),
  rollbackPlan: (planId, reason) =>
    api.post(`/remediation/rollback/${planId}`, { reason }),

  // Knowledge & RAG
  getRunbooks: () => api.get('/knowledge/runbooks'),
  createRunbook: (payload) => api.post('/knowledge/runbooks', payload),
  searchKnowledge: (query, category) => api.post('/knowledge/search', { query, category }),
  recordRunbookFeedback: (runbookId, success) => api.post('/knowledge/feedback', { runbook_id: runbookId, success }),

  // Multi-Node RIO Agents
  getRegisteredNodes: (hostGroup) => api.get('/nodes/', { params: hostGroup && hostGroup !== 'ALL' ? { host_group: hostGroup } : {} }),
  registerNode: (payload) => api.post('/nodes/register', payload),
  bulkRegisterNodes: (nodes) => api.post('/nodes/bulk-register', { nodes }),
  updateNodeLabels: (nodeId, hostGroup, labels) => api.put(`/nodes/${nodeId}/labels`, { host_group: hostGroup, labels }),
  getNodeHistory: (nodeName, limit = 60) => api.get(`/nodes/${encodeURIComponent(nodeName)}/history`, { params: { limit } }),
  deleteNode: (nodeId) => api.delete(`/nodes/${nodeId}`),

  // Application & OS Process Monitoring
  getProcesses: (limit = 300, sortBy = 'cpu_percent', search = '', refresh = false, status = '', minMemory = 0) =>
    api.get('/applications/processes', {
      params: {
        limit,
        sort_by: sortBy,
        ...(search ? { search } : {}),
        ...(status && status !== 'ALL' ? { status } : {}),
        ...(minMemory > 0 ? { min_memory_mb: minMemory } : {}),
        ...(refresh ? { refresh: true } : {})
      }
    }),
  getGroupedApps: (search = '') =>
    api.get('/applications/grouped', { params: search ? { search } : {} }),
  getProcessTree: () => api.get('/applications/tree'),
  getProcessDetail: (pid) => api.get(`/applications/processes/detail/${pid}`),
  getProcessHistory: (processName, nodeName) =>
    api.get(`/applications/processes/${encodeURIComponent(processName)}/history`, {
      params: nodeName ? { node_name: nodeName } : {}
    }),
  getServices: (limit = 50) => api.get('/applications/services', { params: { limit } }),
  getWatchedApps: () => api.get('/applications/watched'),
  addWatchedApp: (payload) => api.post('/applications/watched', payload),
  deleteWatchedApp: (id) => api.delete(`/applications/watched/${id}`),

  // Read-Only Database Monitoring
  getDatabases: () => api.get('/databases/'),
  addDatabase: (payload) => api.post('/databases/', payload),
  probeDatabase: (dbId) => api.post(`/databases/${dbId}/probe`),
  deleteDatabase: (dbId) => api.delete(`/databases/${dbId}`),

  // Network Intelligence & Diagnostics
  getNetworkInterfaces: () => api.get('/network/interfaces'),
  getNetworkProbes: (limit = 30) => api.get('/network/probes', { params: { limit } }),
  runNetworkProbe: (payload) =>
    api.post('/network/probe', { target_host: payload.target_host || payload.target, port: payload.port || 80 }),
  runTraceroute: (host) => api.post('/network/traceroute', { target_host: host }),

  // Isolated Chaos Lab & Research Benchmark
  getChaosLabScenarios: () => api.get('/chaos/scenarios'),
  getChaosExperiments: (limit = 30) => api.get('/chaos/experiments', { params: { limit } }),
  runChaosExperiment: (scenario, target = 'isolated-chaos-lab') => api.post('/chaos/experiments/run', { scenario, target }),
  stopChaosExperiments: () => api.post('/chaos/experiments/stop'),
  getResearchBenchmark: () => api.get('/chaos/benchmark'),
  runResearchBenchmark: () => api.post('/chaos/benchmark/run'),

  // Analytics, RIO-MAP Predictive Engine & Business Intelligence
  getAnalytics: () => api.get('/analytics/'),
  getRioMapPredictions: () => api.get('/analytics/rio-map'),
  getBusinessIntelligence: () => api.get('/analytics/business-intelligence'),

  // Audit Trail
  getAuditTrail: (params) => api.get('/audit/', { params }),

  // Integrations Status, Modular Plugins & Security Events
  getIntegrationsStatus: () => api.get('/integrations/status'),
  updateIntegration: (id, endpoint_url) => api.put(`/integrations/${id}`, { endpoint_url }),
  getCollectorPlugins: () => api.get('/integrations/plugins'),
  testCollectorPlugin: (pluginId) => api.post(`/integrations/plugins/${pluginId}/test`),
  toggleCollectorPlugin: (pluginId, enabled) => api.put(`/integrations/plugins/${pluginId}/toggle`, { enabled }),
  getSecurityEvents: () => api.get('/integrations/security-events'),
  getPrometheusTargets: () => api.get('/integrations/prometheus/targets'),
  verifyLokiIngestion: () => api.post('/integrations/loki/verify-ingestion'),
  queryLokiLogs: (query = '{job=~".+"}', limit = 40) => api.get('/integrations/loki/logs', { params: { query, limit } }),

  // Unified Observability Explorer
  getObservabilitySummary: () => api.get('/observability/summary'),
  runPromqlQuery: (promql = 'up') => api.get('/observability/prometheus/query', { params: { promql } }),
  getObservabilityTraces: (service = '', limit = 40) => api.get('/observability/traces', { params: { ...(service ? { service } : {}), limit } }),
  searchObservabilityLogs: (query = '{job=~".+"}', limit = 60) => api.get('/observability/logs', { params: { query, limit } }),
};

// WebSocket Service with Auto-Reconnect
class WebSocketClient {
  constructor() {
    this.ws = null;
    this.subscribers = new Set();
    this.reconnectTimer = null;
    this.isConnected = false;
  }

  connect() {
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      return;
    }

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws/events`;

    try {
      this.ws = new WebSocket(wsUrl);

      this.ws.onopen = () => {
        this.isConnected = true;
        this.notifySubscribers({ event: 'system_connection', payload: { connected: true } });
        if (this.reconnectTimer) {
          clearInterval(this.reconnectTimer);
          this.reconnectTimer = null;
        }
      };

      this.ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          this.notifySubscribers(data);
        } catch (e) {
          console.debug('Raw WS message:', event.data);
        }
      };

      this.ws.onclose = () => {
        this.isConnected = false;
        this.notifySubscribers({ event: 'system_connection', payload: { connected: false } });
        this.scheduleReconnect();
      };

      this.ws.onerror = () => {
        this.ws.close();
      };
    } catch (e) {
      this.scheduleReconnect();
    }
  }

  scheduleReconnect() {
    if (!this.reconnectTimer) {
      this.reconnectTimer = setInterval(() => {
        this.connect();
      }, 4000);
    }
  }

  subscribe(callback) {
    this.subscribers.add(callback);
    return () => this.subscribers.delete(callback);
  }

  notifySubscribers(data) {
    this.subscribers.forEach((cb) => {
      try {
        cb(data);
      } catch (e) {
        console.error('Subscriber callback error:', e);
      }
    });
  }
}

export const wsClient = new WebSocketClient();
