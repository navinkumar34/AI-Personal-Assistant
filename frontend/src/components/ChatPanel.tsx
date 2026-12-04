
import { useEffect, useRef, useState } from 'react';
import { Send, Bot, User, Loader2, AlertCircle } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import toast from 'react-hot-toast';
import {
    chatApi,
    workflowApi,
    getApiErrorMessage,
    type Message,
} from '../api/client';
import clsx from 'clsx';

export default function ChatPanel() {
    const [messages, setMessages] = useState<Message[]>([]);
    const [input, setInput] = useState('');
    const [loading, setLoading] = useState(false);
    const [conversationId, setConversationId] = useState<number | null>(null);
    const [needsFeedback, setNeedsFeedback] = useState(false);
    const [feedbackLoading, setFeedbackLoading] = useState(false);

    const bottomRef = useRef<HTMLDivElement>(null);
    const textareaRef = useRef<HTMLTextAreaElement>(null);

    // Scroll to the latest message.
    useEffect(() => {
        bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
    }, [messages, loading]);

    // Automatically resize the textarea as the user types.
    useEffect(() => {
        const textarea = textareaRef.current;
        if (!textarea) return;

        textarea.style.height = 'auto';

        const maxHeight = 200;
        const newHeight = Math.min(textarea.scrollHeight, maxHeight);

        textarea.style.height = `${newHeight}px`;
        textarea.style.overflowY =
            textarea.scrollHeight > maxHeight ? 'auto' : 'hidden';
    }, [input]);

    const refreshApprovalStatus = async (message?: Message) => {
        const runId = message?.metadata?.run_id;

        if (typeof runId !== 'string' || !runId) {
            setNeedsFeedback(
                Boolean(message?.metadata?.requires_human_input)
            );
            return;
        }

        try {
            const { data } = await workflowApi.getStatus(runId);
            setNeedsFeedback(
                data.requires_human_input || data.status === 'paused'
            );
        } catch {
            setNeedsFeedback(
                Boolean(message?.metadata?.requires_human_input)
            );
        }
    };

    const sendMessage = async () => {
        // Trim outer whitespace but preserve internal line breaks.
        const content = input.trim();

        if (!content || loading) return;

        setInput('');
        setLoading(true);

        const optimisticId = -Date.now();

        const optimisticMessage: Message = {
            id: optimisticId,
            role: 'user',
            content,
            created_at: new Date().toISOString(),
        };

        setMessages(previous => [...previous, optimisticMessage]);

        try {
            if (conversationId !== null) {
                const { data: assistantMessage } =
                    await chatApi.sendMessage(conversationId, content);

                setMessages(previous => [
                    ...previous.filter(
                        message => message.id !== optimisticId
                    ),
                    { ...optimisticMessage, id: -optimisticId },
                    assistantMessage,
                ]);

                void refreshApprovalStatus(assistantMessage);
            } else {
                const { data: conversation } =
                    await chatApi.startConversation(content);

                setConversationId(conversation.id);
                setMessages(conversation.messages);

                const latest = conversation.messages.at(-1);
                void refreshApprovalStatus(latest);
            }
        } catch (error) {
            setMessages(previous =>
                previous.filter(message => message.id !== optimisticId)
            );

            // Restore the prompt if sending fails.
            setInput(content);

            toast.error(
                getApiErrorMessage(error, 'Failed to send message.')
            );
        } finally {
            setLoading(false);
        }
    };

    const handleKeyDown = (
        event: React.KeyboardEvent<HTMLTextAreaElement>
    ) => {
        if (
            event.key === 'Enter' &&
            !event.shiftKey &&
            !event.ctrlKey &&
            !event.metaKey &&
            !event.nativeEvent.isComposing
        ) {
            event.preventDefault();
            void sendMessage();
        }
    };

    const submitFeedback = async (approved: boolean) => {
        if (conversationId === null || feedbackLoading) return;

        setFeedbackLoading(true);

        try {
            const { data } = await chatApi.submitFeedback(
                conversationId,
                approved ? 'Approved' : 'Rejected',
                approved
            );

            setMessages(previous => [
                ...previous,
                {
                    id: Date.now(),
                    role: 'assistant',
                    content: data.response,
                    created_at: new Date().toISOString(),
                    metadata: {
                        run_id: data.run_id,
                        requires_human_input: data.status === 'paused',
                    },
                },
            ]);

            setNeedsFeedback(data.status === 'paused');

            toast.success(
                approved
                    ? 'Approval submitted.'
                    : 'Rejection submitted.'
            );
        } catch (error) {
            toast.error(
                getApiErrorMessage(error, 'Failed to submit feedback.')
            );
        } finally {
            setFeedbackLoading(false);
        }
    };

    return (
        <div className="flex flex-col h-full bg-gray-50">

            {/* Chat messages */}
            <div className="flex-1 overflow-y-auto p-4 space-y-4">

                {messages.length === 0 && (
                    <div className="text-center text-gray-400 mt-20">
                        <Bot
                            size={48}
                            className="mx-auto mb-4 text-indigo-300"
                        />

                        <p className="text-lg font-medium">
                            How can I help you today?
                        </p>

                        <p className="text-sm mt-1">
                            Try: "Create a task", "Search the web",
                            or "Find info in my documents"
                        </p>

                        <p className="text-xs mt-3 text-gray-400">
                            Tip: Use Shift + Enter to write multiline prompts.
                        </p>
                    </div>
                )}

                {messages.map(message => (
                    <div
                        key={message.id}
                        className={clsx(
                            'flex gap-3 max-w-4xl',
                            message.role === 'user'
                                ? 'ml-auto flex-row-reverse'
                                : ''
                        )}
                    >
                        {/* Avatar */}
                        <div
                            className={clsx(
                                'w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0',
                                message.role === 'user'
                                    ? 'bg-indigo-600'
                                    : 'bg-gray-200'
                            )}
                        >
                            {message.role === 'user' ? (
                                <User
                                    size={16}
                                    className="text-white"
                                />
                            ) : (
                                <Bot
                                    size={16}
                                    className="text-gray-600"
                                />
                            )}
                        </div>

                        {/* Message content */}
                        <div
                            className={clsx(
                                'rounded-2xl px-4 py-3 max-w-[85%] min-w-0 text-sm',
                                message.role === 'user'
                                    ? 'bg-indigo-600 text-white'
                                    : 'bg-white border border-gray-200 text-gray-800'
                            )}
                        >
                            {message.role === 'assistant' ? (
                                <div className="prose prose-sm max-w-none break-words">
                                    <ReactMarkdown>
                                        {message.content}
                                    </ReactMarkdown>
                                </div>
                            ) : (
                                <div className="whitespace-pre-wrap break-words">
                                    {message.content}
                                </div>
                            )}

                            {typeof message.metadata?.agent === 'string' &&
                                message.metadata.agent && (
                                    <span className="text-xs text-gray-400 mt-2 block">
                                        via {message.metadata.agent} agent
                                    </span>
                                )}
                        </div>
                    </div>
                ))}

                {/* Loading indicator */}
                {loading && (
                    <div className="flex gap-3">
                        <div className="w-8 h-8 rounded-full bg-gray-200 flex items-center justify-center">
                            <Bot
                                size={16}
                                className="text-gray-600"
                            />
                        </div>

                        <div className="bg-white border border-gray-200 rounded-2xl px-4 py-3">
                            <Loader2
                                size={16}
                                className="animate-spin text-indigo-500"
                            />
                        </div>
                    </div>
                )}

                {/* Human approval */}
                {needsFeedback && (
                    <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 max-w-3xl">
                        <div className="flex items-center gap-2 mb-3">
                            <AlertCircle
                                size={18}
                                className="text-amber-600"
                            />

                            <span className="font-medium text-amber-800">
                                Action requires your approval
                            </span>
                        </div>

                        <div className="flex gap-2">
                            <button
                                onClick={() => submitFeedback(true)}
                                disabled={feedbackLoading}
                                className="px-4 py-2 bg-green-600 text-white rounded-lg text-sm hover:bg-green-700 disabled:opacity-50"
                            >
                                {feedbackLoading
                                    ? 'Submitting…'
                                    : 'Approve ✓'}
                            </button>

                            <button
                                onClick={() => submitFeedback(false)}
                                disabled={feedbackLoading}
                                className="px-4 py-2 bg-red-500 text-white rounded-lg text-sm hover:bg-red-600 disabled:opacity-50"
                            >
                                Reject ✗
                            </button>
                        </div>
                    </div>
                )}

                <div ref={bottomRef} />
            </div>

            {/* Multiline message composer */}
            <div className="border-t bg-white p-4">
                <div className="flex gap-3 max-w-4xl mx-auto items-end">

                    <div className="flex-1 border border-gray-300 rounded-xl bg-white focus-within:ring-2 focus-within:ring-indigo-500 focus-within:border-indigo-500">
                        <textarea
                            ref={textareaRef}
                            value={input}
                            onChange={event =>
                                setInput(event.target.value)
                            }
                            onKeyDown={handleKeyDown}
                            placeholder="Message your AI assistant... (Shift + Enter for a new line)"
                            disabled={loading}
                            rows={1}
                            className="block w-full min-h-[48px] max-h-[200px] resize-none overflow-y-hidden rounded-xl px-4 py-3 text-sm leading-6 focus:outline-none disabled:opacity-50"
                        />
                    </div>

                    <button
                        onClick={() => void sendMessage()}
                        disabled={loading || !input.trim()}
                        aria-label="Send message"
                        title="Send message"
                        className="h-12 w-12 flex-shrink-0 flex items-center justify-center bg-indigo-600 text-white rounded-xl hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                    >
                        {loading ? (
                            <Loader2
                                size={18}
                                className="animate-spin"
                            />
                        ) : (
                            <Send size={18} />
                        )}
                    </button>
                </div>

                <p className="text-xs text-gray-400 text-center mt-2">
                    Enter to send · Shift + Enter for a new line
                </p>
            </div>
        </div>
    );
}
