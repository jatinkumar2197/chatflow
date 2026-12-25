import { useEffect, useRef, useState, useCallback } from "react";
import { useAuth } from "../hooks/useAuth";
import { useSocket } from "../hooks/useSocket";
import { fetchMessages, sendMessageRest, editMessageRest, deleteMessageRest } from "../services/api";
import socketService from "../services/socket";
import MessageBubble from "./MessageBubble.jsx";
import TypingIndicator from "./TypingIndicator.jsx";
import EmojiPicker from "./EmojiPicker.jsx";
import { API_BASE_URL } from "../services/api";
import { resolveAssetUrl, initials, formatLastSeen } from "../utils/format";

function merge(previous, incoming) {
  const byId = new Map(previous.map(m => [m.id, m]));
  for (const message of incoming) {
    const old = byId.get(message.id);
    if (old?.is_deleted || (old?.is_edited && !message.is_edited && !message.is_deleted)) continue;
    byId.set(message.id, {...message, is_read:message.is_read || !!old?.is_read,
      is_delivered:message.is_delivered || !!old?.is_delivered});
  }
  return [...byId.values()].sort((a,b) => a.id-b.id);
}

export default function ChatBox({ partner, onBack, refresh }) {
  const { user } = useAuth();
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [partnerTyping, setPartnerTyping] = useState(false);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [older, setOlder] = useState(false);
  const bottomRef = useRef(null);
  const typingTimeout = useRef(null);
  const lastId = messages.at(-1)?.id;

  const load = useCallback(async (offset = 0) => {
    try {
      const { data } = await fetchMessages(partner.id, offset);
      setMessages(prev => merge(prev, data));
      setOlder(data.length === 100);
      setError("");
    } catch { setError("Could not load messages. Reopen the conversation to retry."); }
    finally { setLoading(false); }
  }, [partner.id]);

  useEffect(() => {
    load();
    return () => clearTimeout(typingTimeout.current);
  }, [load]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [lastId, partnerTyping]);

  const handleEvent = useCallback(
    (payload) => {
      if (payload.type === "ready") load();
      if (payload.type === "delivered")
        setMessages(prev => prev.map(m => m.id === payload.id ? {...m, is_delivered:true} : m));

      if (payload.type === "message") {
        const m = payload.data;
        const isForThisThread =
          (m.sender_id === partner.id && m.receiver_id === user.id) ||
          (m.sender_id === user.id && m.receiver_id === partner.id);
        if (isForThisThread) {
          setMessages((prev) => merge(prev, [m]));
          if (m.sender_id === partner.id) {
            socketService.sendRead(partner.id);
          }
        }
      } else if (payload.type === "typing" && payload.sender_id === partner.id) {
        setPartnerTyping(payload.is_typing);
        clearTimeout(typingTimeout.current);
        if (payload.is_typing) {
          typingTimeout.current = setTimeout(() => setPartnerTyping(false), 3000);
        }
      } else if (payload.type === "read_receipt" && payload.reader_id === partner.id) {
        setMessages((prev) =>
          prev.map((m) => (m.receiver_id === partner.id ? { ...m, is_read: true } : m))
        );
      } else if (payload.type === "message_edited") {
        setMessages((prev) =>
          prev.map((m) => (m.id === payload.data.id ? payload.data : m))
        );
      } else if (payload.type === "message_deleted") {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === payload.data.id ? { ...m, is_deleted: true, message: "This message was deleted" } : m
          )
        );
      }
    },
    [partner, user, load]
  );

  useSocket(handleEvent);

  const handleSend = async () => {
    const text = draft.trim();
    if (!text || sending) return;
    setSending(true);
    setError("");
    socketService.sendTyping(partner.id, false);
    try {
      const { data } = await sendMessageRest({receiver_id:partner.id, message:text});
      setMessages(prev => merge(prev, [data]));
      setDraft(value => value === draft ? "" : value);
      if (!socketService.ready) refresh();
    } catch {
      setError("Send not confirmed. Check the chat before retrying.");
    } finally { setSending(false); }
  };

  const handleTyping = (value) => {
    setDraft(value);
    if (!partner) return;
    socketService.sendTyping(partner.id, value.length > 0);
  };

  const handleEdit = async (id, text) => {
    try {
      const {data} = await editMessageRest(id, {message:text});
      setMessages(prev => merge(prev, [data]));
      refresh();
    } catch { setError("Could not save your edit."); }
  };

  const handleDelete = async id => {
    try {
      await deleteMessageRest(id);
      setMessages(prev => prev.map(m => m.id === id ? {...m, is_deleted:true, message:"This message was deleted"} : m));
      refresh();
    } catch { setError("Could not delete your message."); }
  };

  return (
    <div className="flex-1 min-w-0 flex flex-col h-full bg-slate-50">
      <div className="h-16 flex items-center gap-3 px-4 border-b border-slate-200 bg-white shrink-0">
        <button className="sm:hidden px-1 text-xl" aria-label="Back to conversations" onClick={onBack}>←</button>
        {partner.profile_image ? (
          <img
            src={resolveAssetUrl(partner.profile_image, API_BASE_URL)}
            alt={partner.username}
            className="w-9 h-9 rounded-full object-cover"
          />
        ) : (
          <div className="w-9 h-9 rounded-full bg-brand-100 text-brand-700 flex items-center justify-center text-xs font-semibold">
            {initials(partner.username)}
          </div>
        )}
        <div>
          <p className="font-medium text-sm text-slate-800">{partner.username}</p>
          <p className="text-xs text-slate-400">
            {partner.is_online ? "Online" : `Last seen ${formatLastSeen(partner.last_seen)}`}
          </p>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto py-4 space-y-2">
        {older && <button className="block mx-auto text-xs text-brand-600" onClick={() => load(messages.length)}>Load earlier messages</button>}
        {loading ? (
          <p className="text-center text-sm text-slate-400">Loading messages...</p>
        ) : messages.length === 0 ? (
          <p className="text-center text-sm text-slate-400">Say hello 👋 to start the conversation</p>
        ) : (
          messages.map((m) => (
            <MessageBubble
              key={m.id}
              message={m}
              isOwn={m.sender_id === user.id}
              onEdit={handleEdit}
              onDelete={handleDelete}
            />
          ))
        )}
        {partnerTyping && <TypingIndicator username={partner.username} />}
        <div ref={bottomRef} />
      </div>

      {error && <p role="alert" className="text-center p-2 text-sm text-red-700">{error}</p>}
      <div className="p-3 border-t border-slate-200 bg-white flex items-center gap-2 shrink-0">
        <EmojiPicker onSelect={(emoji) => setDraft((d) => d + emoji)} />
        <input
          maxLength={4000} value={draft}
          onChange={(e) => handleTyping(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleSend()}
          placeholder="Type a message..."
          className="min-w-0 flex-1 px-4 py-2.5 rounded-full bg-slate-100 text-sm focus:outline-none focus:ring-2 focus:ring-brand-400"
        />
        <button
          onClick={handleSend}
          disabled={!draft.trim() || sending}
          className="px-4 py-2.5 rounded-full bg-brand-500 text-white text-sm font-medium disabled:opacity-40"
        >
          Send
        </button>
      </div>
    </div>
  );
}
