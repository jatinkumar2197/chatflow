import { API_BASE_URL } from "./api";

const base = (import.meta.env.VITE_WS_BASE_URL || API_BASE_URL).replace(/^http/, "ws").replace(/\/+$/, "");

class SocketService {
  listeners = new Set();
  ready = false;

  connect(token) {
    if (this.token === token && this.socket?.readyState < 2) return;
    this.disconnect();
    this.token = token;
    this.open();
  }

  open() {
    const ws = new WebSocket(base + "/api/ws");
    this.socket = ws;
    ws.onopen = () => {
      if (ws === this.socket) ws.send(this.token);
    };
    ws.onmessage = ({data}) => {
      if (ws !== this.socket) return;
      let event;
      try { event = JSON.parse(data); } catch { return; }
      if (event.type === "ready") this.ready = true;
      if (event.type === "message") this.send({type:"delivered", id:event.data.id});
      this.listeners.forEach(fn => fn(event));
    };
    ws.onclose = ({code}) => {
      if (this.socket !== ws) return;
      this.ready = false;
      if (code === 1008) {
        if (localStorage.getItem("chatflow_token") === this.token) {
          localStorage.removeItem("chatflow_token");
          localStorage.removeItem("chatflow_user");
          window.location.replace("/login");
        }
        return;
      }
      this.listeners.forEach(fn => fn({type:"disconnected"}));
      if (this.token) this.timer = setTimeout(() => this.open(), 2000);
    };
  }

  disconnect() {
    clearTimeout(this.timer);
    this.token = null;
    this.ready = false;
    this.socket?.close();
    this.socket = null;
  }

  send(event) {
    if (this.ready && this.socket?.readyState === WebSocket.OPEN)
      this.socket.send(JSON.stringify(event));
  }

  sendTyping(id, isTyping) {
    this.send({type:"typing", receiver_id:id, is_typing:isTyping});
  }

  sendRead(id) { this.send({type:"read", sender_id:id}); }

  subscribe(callback) {
    this.listeners.add(callback);
    return () => this.listeners.delete(callback);
  }
}

export default new SocketService();
