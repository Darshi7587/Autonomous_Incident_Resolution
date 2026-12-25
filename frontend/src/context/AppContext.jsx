import React, { createContext, useContext, useState, useEffect } from 'react';
import { wsClient, nexusApi } from '../services/api';

const AppContext = createContext();

export const AppProvider = ({ children }) => {
  const [wsConnected, setWsConnected] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [integrationsHealth, setIntegrationsHealth] = useState([]);
  const [latestTelemetry, setLatestTelemetry] = useState(null);
  const [lastAgentEvent, setLastAgentEvent] = useState(null);
  const [lastIncidentEvent, setLastIncidentEvent] = useState(null);
  const [currentUser, setCurrentUser] = useState({ username: 'operator_admin', role: 'admin', authenticated: false });

  useEffect(() => {
    wsClient.connect();

    // Verify existing JWT token if stored
    const savedToken = localStorage.getItem('nexus_token');
    if (savedToken) {
      nexusApi.getProfile()
        .then((res) => {
          setCurrentUser({
            username: res.data.username,
            role: res.data.role,
            authenticated: true
          });
        })
        .catch(() => {
          localStorage.removeItem('nexus_token');
        });
    }

    const unsubscribe = wsClient.subscribe((msg) => {
      if (msg.event === 'system_connection') {
        setWsConnected(msg.payload.connected);
      } else if (msg.event === 'telemetry_tick') {
        setLatestTelemetry(msg.payload);
      } else if (msg.event === 'agent_activity') {
        setLastAgentEvent(msg.payload);
      } else if (msg.event === 'new_incident') {
        setLastIncidentEvent(msg.payload);
        addNotification({
          type: 'danger',
          title: 'New Incident Detected',
          message: msg.payload.title,
          timestamp: new Date().toLocaleTimeString()
        });
      } else if (msg.event === 'incident_updated') {
        setLastIncidentEvent(msg.payload);
      } else if (msg.event === 'incident_resolved') {
        setLastIncidentEvent(msg.payload);
        addNotification({
          type: 'success',
          title: 'Incident Resolved & Verified',
          message: `Incident ${msg.payload.incident_id.slice(0, 8)}... verified & resolved.`,
          timestamp: new Date().toLocaleTimeString()
        });
      }
    });

    refreshIntegrations();
    const intTimer = setInterval(refreshIntegrations, 30000);
    return () => {
      clearInterval(intTimer);
      unsubscribe();
    };
  }, []);

  const refreshIntegrations = () => {
    nexusApi.getIntegrationsStatus()
      .then((res) => setIntegrationsHealth(Array.isArray(res.data) ? res.data : []))
      .catch((err) => {
        console.debug('Failed to fetch integrations:', err);
        setTimeout(() => {
          nexusApi.getIntegrationsStatus()
            .then((res) => setIntegrationsHealth(Array.isArray(res.data) ? res.data : []))
            .catch(() => {});
        }, 4000);
      });
  };

  const loginUser = async (username, password) => {
    const res = await nexusApi.login(username, password);
    localStorage.setItem('nexus_token', res.data.access_token);
    setCurrentUser({
      username: res.data.username,
      role: res.data.role,
      authenticated: true
    });
    addNotification({
      type: 'success',
      title: 'Authenticated',
      message: `Signed in as ${res.data.username} (${res.data.role}).`,
      timestamp: new Date().toLocaleTimeString()
    });
    return res.data;
  };

  const logoutUser = () => {
    localStorage.removeItem('nexus_token');
    setCurrentUser({ username: 'operator_admin', role: 'admin', authenticated: false });
  };

  const addNotification = (notif) => {
    const id = Date.now() + Math.random();
    setNotifications((prev) => [{ id, ...notif }, ...prev.slice(0, 6)]);
    setTimeout(() => {
      setNotifications((prev) => prev.filter((n) => n.id !== id));
    }, 6000);
  };

  return (
    <AppContext.Provider
      value={{
        wsConnected,
        notifications,
        addNotification,
        integrationsHealth,
        refreshIntegrations,
        latestTelemetry,
        lastAgentEvent,
        lastIncidentEvent,
        currentUser,
        loginUser,
        logoutUser
      }}
    >
      {children}
    </AppContext.Provider>
  );
};

export const useApp = () => useContext(AppContext);
