import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Toaster } from 'react-hot-toast';
import { useState } from 'react';
import type { FC } from 'react';
import ChatPanel from './components/ChatPanel';
import TaskPanel from './components/TaskPanel';
import DocumentPanel from './components/DocumentPanel';
import CalendarPanel from './components/CalendarPanel';
import { MessageSquare, CheckSquare, FileText, Calendar } from 'lucide-react';

const queryClient = new QueryClient();

type Tab = 'chat' | 'tasks' | 'documents' | 'calendar';

interface TabDef {
  id: Tab;
  label: string;
  Icon: FC<{ size: number; className?: string }>;
}

const TABS: TabDef[] = [
  { id: 'chat', label: 'Chat', Icon: MessageSquare },
  { id: 'tasks', label: 'Tasks', Icon: CheckSquare },
  { id: 'documents', label: 'Documents', Icon: FileText },
  { id: 'calendar', label: 'Calendar', Icon: Calendar },
];

export default function App() {
  const [activeTab, setActiveTab] = useState<Tab>('chat');

  return (
    <QueryClientProvider client={queryClient}>
      <div className="flex flex-col h-screen bg-gray-50">
        {/* Header */}
        <header className="bg-indigo-700 text-white px-6 py-4 shadow">
          <h1 className="text-xl font-bold">🤖 AI Personal Assistant</h1>
          <p className="text-indigo-200 text-sm">Powered by LangGraph + Multi-Agent AI</p>
        </header>

        {/* Tabs */}
        <nav className="bg-white border-b flex gap-1 px-4 pt-2">
          {TABS.map(({ id, label, Icon }) => (
            <button
              key={id}
              onClick={() => setActiveTab(id)}
              className={`flex items-center gap-2 px-4 py-2 text-sm font-medium border-b-2 transition-colors ${activeTab === id
                  ? 'border-indigo-600 text-indigo-600'
                  : 'border-transparent text-gray-500 hover:text-gray-700'
                }`}
            >
              <Icon size={16} />
              {label}
            </button>
          ))}
        </nav>

        {/* Content */}
        <main className="flex-1 overflow-hidden">
          {activeTab === 'chat' && <ChatPanel />}
          {activeTab === 'tasks' && <TaskPanel />}
          {activeTab === 'documents' && <DocumentPanel />}
          {activeTab === 'calendar' && <CalendarPanel />}
        </main>
      </div>
      <Toaster position="top-right" />
    </QueryClientProvider>
  );
}
