"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";

import { useAuth } from "@/components/auth-provider";
import {
  clearChatMessages,
  deleteConversation,
  extractErrorMessage,
  listChatMessages,
  listConversations,
  renameConversation,
  sendChatMessage,
} from "@/lib/api";
import type { ChatMessageItem, Conversation } from "@/types/tempo";

interface ChatContextValue {
  conversations: Conversation[];
  conversationsLoading: boolean;
  activeConversationId: string | null;
  activeConversation: Conversation | null;
  messages: ChatMessageItem[];
  messagesLoading: boolean;
  isSending: boolean;
  chatError: string | null;
  selectConversation: (id: string | null) => void;
  startNewConversation: () => void;
  sendMessage: (text: string, weekStart?: string) => void;
  clearActiveConversation: () => void;
  renameConv: (id: string, title: string) => void;
  deleteConv: (id: string) => void;
  dismissError: () => void;
}

const ChatContext = createContext<ChatContextValue | null>(null);

export function ChatProvider({ children }: { children: ReactNode }) {
  const { isAuthenticated } = useAuth();
  const queryClient = useQueryClient();

  // Starts as null on fresh app load so the user begins in a clean new conversation.
  // All past conversations remain accessible on the /chat page.
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [chatError, setChatError] = useState<string | null>(null);

  const { data: conversations = [], isLoading: conversationsLoading } = useQuery({
    queryKey: ["conversations"],
    queryFn: listConversations,
    enabled: isAuthenticated,
  });

  const activeConversation =
    conversations.find((c) => c.id === activeConversationId) ?? null;

  const { data: messages = [], isLoading: messagesLoading } = useQuery({
    queryKey: ["chat-messages", activeConversationId],
    queryFn: () => listChatMessages(activeConversationId),
    enabled: isAuthenticated && Boolean(activeConversationId),
  });

  const sendMutation = useMutation({
    mutationFn: ({ text, weekStart }: { text: string; weekStart?: string }) =>
      sendChatMessage(text, weekStart, activeConversationId),
    onMutate: () => setChatError(null),
    onSuccess: (res) => {
      const convId = res.conversation.id;
      setActiveConversationId(convId);
      // Immediately update the cached messages for this conversation so both
      // /calendar and /chat reflect the new turn with zero reload.
      queryClient.setQueryData<ChatMessageItem[]>(["chat-messages", convId], (prev = []) => [
        ...prev,
        res.user_message,
        res.assistant_message,
      ]);
      void queryClient.invalidateQueries({ queryKey: ["conversations"] });
      void queryClient.invalidateQueries({ queryKey: ["chat-messages", convId] });
      void queryClient.invalidateQueries({ queryKey: ["plan-proposals"] });
      void queryClient.invalidateQueries({ queryKey: ["insights"] });
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: (err) => {
      setChatError(
        extractErrorMessage(err, "Tempo AI is currently unavailable. Please try again.")
      );
    },
  });

  const clearMutation = useMutation({
    mutationFn: () => clearChatMessages(activeConversationId),
    onSuccess: () => {
      setChatError(null);
      if (activeConversationId) {
        queryClient.setQueryData<ChatMessageItem[]>(["chat-messages", activeConversationId], []);
      }
      void queryClient.invalidateQueries({ queryKey: ["conversations"] });
    },
  });

  const renameMutation = useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) => renameConversation(id, title),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["conversations"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteConversation(id),
    onSuccess: (_, deletedId) => {
      if (activeConversationId === deletedId) {
        setActiveConversationId(null);
      }
      queryClient.removeQueries({ queryKey: ["chat-messages", deletedId] });
      void queryClient.invalidateQueries({ queryKey: ["conversations"] });
    },
  });

  const selectConversation = useCallback((id: string | null) => {
    setActiveConversationId(id);
    setChatError(null);
  }, []);

  const startNewConversation = useCallback(() => {
    setActiveConversationId(null);
    setChatError(null);
  }, []);

  const sendMessage = useCallback(
    (text: string, weekStart?: string) => {
      sendMutation.mutate({ text, weekStart });
    },
    [sendMutation]
  );

  const clearActiveConversation = useCallback(() => {
    if (!activeConversationId) return;
    clearMutation.mutate();
  }, [activeConversationId, clearMutation]);

  const renameConv = useCallback(
    (id: string, title: string) => {
      renameMutation.mutate({ id, title });
    },
    [renameMutation]
  );

  const deleteConv = useCallback(
    (id: string) => {
      deleteMutation.mutate(id);
    },
    [deleteMutation]
  );

  const dismissError = useCallback(() => setChatError(null), []);

  return (
    <ChatContext.Provider
      value={{
        conversations,
        conversationsLoading,
        activeConversationId,
        activeConversation,
        messages: activeConversationId ? messages : [],
        messagesLoading: Boolean(activeConversationId) && messagesLoading,
        isSending: sendMutation.isPending,
        chatError,
        selectConversation,
        startNewConversation,
        sendMessage,
        clearActiveConversation,
        renameConv,
        deleteConv,
        dismissError,
      }}
    >
      {children}
    </ChatContext.Provider>
  );
}

export function useChat(): ChatContextValue {
  const ctx = useContext(ChatContext);
  if (!ctx) {
    throw new Error("useChat must be used inside ChatProvider");
  }
  return ctx;
}
