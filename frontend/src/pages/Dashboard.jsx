import { useEffect, useState, useCallback, useRef } from "react";
import { useLocation, useNavigate, Link } from "react-router-dom";
import Navbar from "../components/Navbar.jsx";
import Sidebar from "../components/Sidebar.jsx";
import ChatBox from "../components/ChatBox.jsx";
import { fetchUsers, fetchConversations } from "../services/api";
import { useSocket } from "../hooks/useSocket";
import socket from "../services/socket";

export default function Dashboard() {
  const [users, setUsers] = useState([]);
  const [conversations, setConversations] = useState([]);
  const [active, select] = useState(null);
  const [connected, setConnected] = useState(socket.ready);
  const [error, setError] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const sequence = useRef(0);

  const loadData = useCallback(async () => {
    const id = ++sequence.current;
    try {
      const [people, chats] = await Promise.all([fetchUsers(), fetchConversations()]);
      if (id !== sequence.current) return;
      setUsers(people.data);
      setConversations(chats.data);
      setError(false);
    } catch { if (id === sequence.current) setError(true); }
  }, []);

  useEffect(() => { loadData(); }, [loadData]);
  useEffect(() => {
    if (location.state?.startChatWith) {
      select(location.state.startChatWith);
      navigate(location.pathname, { replace:true, state:{} });
    }
  }, [location, navigate]);

  useSocket(useCallback(({type}) => {
    if (type === "disconnected") setConnected(false);
    if (type === "ready") setConnected(true);
    if (["ready","presence","message","message_edited","message_deleted","seen"].includes(type))
      loadData();
  }, [loadData]));

  const partner = users.find(u => u.id === active?.id) || active;
  return (
    <div className="h-dvh flex flex-col">
      <Navbar />
      {error ? <button onClick={loadData} className="p-2 bg-red-50 text-red-700 text-sm">Could not load chats. Retry</button>
        : !connected && <p role="status" className="text-center text-xs bg-amber-50 p-1">Connecting to live chat…</p>}
      <div className="flex-1 flex overflow-hidden">
        <div className={(active ? "hidden sm:flex" : "flex") + " w-full sm:w-auto"}>
          <Sidebar users={users} conversations={conversations} activeUserId={active?.id} onSelectUser={select} />
        </div>
        <div className={(active ? "flex" : "hidden sm:flex") + " flex-1 min-w-0"}>
          {partner ?
            <ChatBox key={partner.id} partner={partner} onBack={() => select(null)} refresh={loadData} /> :
            <div className="m-auto text-center max-w-sm px-6">
              <div className="mx-auto mb-6 w-16 h-16 grid place-items-center bg-brand-100 rounded-3xl text-brand-600">
                <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
                  <path d="M6 18l-3 3V8a5 5 0 0 1 5-5h8a5 5 0 0 1 5 5v5a5 5 0 0 1-5 5Z"/><path d="M8 9h8m-8 4h5"/>
                </svg>
              </div>
              <h1 className="text-xl font-semibold tracking-tight">Start a conversation</h1>
              <p className="mt-2 mb-5 text-sm leading-6 text-slate-500">Choose someone from the list or share your personal QR code to invite a friend.</p>
              <Link to="/profile" className="text-sm font-medium text-brand-600">Show my QR code →</Link>
            </div>}
        </div>
      </div>
    </div>
  );
}
