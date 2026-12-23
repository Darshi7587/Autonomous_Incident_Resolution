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

  // Service Topology
  getTopology: () => api.get('/topology/'),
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

  // Analytics
  getAnalytics: () => api.get('/analytics/'),

  // Audit Trail
  getAuditTrail: (params) => api.get('/audit/', { params }),

  // Integrations Status & Configuration
  getIntegrationsStatus: () => api.get('/integrations/status'),
  updateIntegration: (id, endpoint_url) => api.put(`/integrations/${id}`, { endpoint_url }),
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
