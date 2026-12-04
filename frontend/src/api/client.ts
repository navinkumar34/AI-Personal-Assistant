import axios, { type AxiosError } from 'axios';

const configuredBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim();

export const api = axios.create({
    // Local Vite development proxies /api to FastAPI. Docker uses nginx.
    // Set VITE_API_BASE_URL only when the API is hosted on another origin.
    baseURL: configuredBaseUrl || '/api',
    timeout: 60_000,
    headers: { Accept: 'application/json' },
});

api.interceptors.response.use(
    response => response,
    (error: AxiosError<{ detail?: string | Array<{ msg?: string }> }>) => {
        if (error.response?.data?.detail) {
            const detail = error.response.data.detail;
            const message = Array.isArray(detail)
                ? detail.map(item => item.msg).filter(Boolean).join('; ')
                : detail;
            error.message = message || error.message;
        } else if (error.code === 'ECONNABORTED') {
            error.message = 'The request timed out. The backend may still be processing it.';
        } else if (!error.response) {
            error.message = 'Cannot reach the backend. Check that FastAPI is running at http://localhost:8000.';
        }
        return Promise.reject(error);
    },
);

export function getApiErrorMessage(error: unknown, fallback: string): string {
    return error instanceof Error && error.message ? error.message : fallback;
}

export interface Message {
    id: number;
    role: 'user' | 'assistant';
    content: string;
    created_at: string;
    metadata?: Record<string, unknown>;
}

export interface Conversation {
    id: number;
    title?: string | null;
    messages: Message[];
    created_at: string;
}

export interface FeedbackResponse {
    status: 'paused' | 'completed' | string;
    approved: boolean;
    response: string;
    run_id: string;
}

export type TaskPriority = 'low' | 'medium' | 'high' | 'urgent';
export type TaskStatus = 'todo' | 'in_progress' | 'completed' | 'cancelled';

export interface Task {
    id: number;
    title: string;
    description?: string | null;
    priority: TaskPriority;
    status: TaskStatus;
    due_date?: string | null;
    created_at: string;
}

export interface CreateTaskInput {
    title: string;
    description?: string;
    priority?: TaskPriority;
    due_date?: string;
}

export interface UpdateTaskInput {
    title?: string;
    description?: string;
    priority?: TaskPriority;
    status?: TaskStatus;
    due_date?: string | null;
}

export interface Document {
    id: number;
    filename: string;
    file_type: string;
    file_size: number;
    chunk_count: number;
    created_at: string;
}

export interface SearchResultItem {
    text: string;
    score: number;
    metadata: Record<string, unknown>;
}

export interface CalendarEvent {
    id: string;
    title: string;
    date: string;
    time: string;
    end_time?: string | null;
    duration_minutes: number;
    description?: string | null;
    attendees?: string[] | null;
    created_at: string;
}

export interface CreateCalendarEventInput {
    title: string;
    date: string;
    time: string;
    duration_minutes?: number;
    description?: string;
    attendees?: string[];
}

export interface UpdateCalendarEventInput {
    title?: string;
    date?: string;
    time?: string;
    duration_minutes?: number;
    description?: string;
}

export interface WorkflowStatus {
    run_id: string;
    status: 'running' | 'paused' | 'completed' | 'error' | string;
    current_agent?: string | null;
    requires_human_input: boolean;
    last_message?: string | null;
}

export const workflowApi = {
    getStatus: (runId: string) =>
        api.get<WorkflowStatus>(`/workflow/${encodeURIComponent(runId)}/status`),
};

export const chatApi = {
    startConversation: (content: string, userId = 1) =>
        api.post<Conversation>('/chat', { content, user_id: userId }),
    sendMessage: (conversationId: number, content: string, userId = 1) =>
        api.post<Message>(`/chat/${conversationId}/message`, { content, user_id: userId }),
    getHistory: (conversationId: number, userId = 1) =>
        api.get<Conversation>(`/chat/${conversationId}/history`, { params: { user_id: userId } }),
    submitFeedback: (conversationId: number, feedback: string, approved: boolean) =>
        api.post<FeedbackResponse>(`/chat/${conversationId}/feedback`, { feedback, approved }),
};

export const tasksApi = {
    getAll: (status?: TaskStatus, priority?: TaskPriority, userId = 1) =>
        api.get<Task[]>('/tasks', { params: { status, priority, user_id: userId } }),
    create: (data: CreateTaskInput, userId = 1) =>
        api.post<Task>('/tasks', data, { params: { user_id: userId } }),
    update: (id: number, data: UpdateTaskInput, userId = 1) =>
        api.put<Task>(`/tasks/${id}`, data, { params: { user_id: userId } }),
    delete: (id: number, userId = 1) =>
        api.delete<void>(`/tasks/${id}`, { params: { user_id: userId } }),
};

export const documentsApi = {
    getAll: (userId = 1) =>
        api.get<Document[]>('/documents', { params: { user_id: userId } }),
    upload: (file: File, userId = 1) => {
        const form = new FormData();
        form.append('file', file);
        // Let Axios/browser set the multipart boundary automatically.
        return api.post<Document>('/documents/upload', form, {
            params: { user_id: userId },
        });
    },
    delete: (id: number, userId = 1) =>
        api.delete<void>(`/documents/${id}`, { params: { user_id: userId } }),
    search: (query: string, topK = 5, userId = 1) =>
        api.post<SearchResultItem[]>('/documents/search', { query, top_k: topK }, {
            params: { user_id: userId },
        }),
};

export const calendarApi = {
    getAll: (days = 7, userId = 1) =>
        api.get<CalendarEvent[]>('/calendar', { params: { days, user_id: userId } }),
    create: (data: CreateCalendarEventInput, userId = 1) =>
        api.post<CalendarEvent>('/calendar', data, { params: { user_id: userId } }),
    update: (eventId: string, data: UpdateCalendarEventInput, userId = 1) =>
        api.put<CalendarEvent>(`/calendar/${encodeURIComponent(eventId)}`, data, { params: { user_id: userId } }),
    get: (eventId: string, userId = 1) =>
        api.get<CalendarEvent>(`/calendar/${encodeURIComponent(eventId)}`, {
            params: { user_id: userId },
        }),
    delete: (eventId: string, userId = 1) =>
        api.delete<void>(`/calendar/${encodeURIComponent(eventId)}`, {
            params: { user_id: userId },
        }),
};
