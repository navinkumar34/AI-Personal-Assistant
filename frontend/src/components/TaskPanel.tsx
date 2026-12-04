import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Plus, Trash2, CheckCircle, Circle, Loader2 } from 'lucide-react';
import toast from 'react-hot-toast';
import { tasksApi, getApiErrorMessage, type TaskStatus } from '../api/client';
import clsx from 'clsx';

const PRIORITY_COLORS: Record<string, string> = {
  urgent: 'bg-red-100 text-red-700',
  high: 'bg-orange-100 text-orange-700',
  medium: 'bg-yellow-100 text-yellow-700',
  low: 'bg-green-100 text-green-700',
};

export default function TaskPanel() {
  const [newTitle, setNewTitle] = useState('');
  const [filter, setFilter] = useState<TaskStatus | undefined>();
  const queryClient = useQueryClient();

  const { data: tasks = [], isLoading } = useQuery({
    queryKey: ['tasks', filter],
    queryFn: () => tasksApi.getAll(filter).then(r => r.data),
  });

  const createMutation = useMutation({
    mutationFn: (title: string) => tasksApi.create({ title, priority: 'medium' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tasks'] });
      setNewTitle('');
      toast.success('Task created!');
    },
    onError: (error: unknown) => toast.error(getApiErrorMessage(error, 'Failed to create task')),
  });

  const toggleMutation = useMutation({
    mutationFn: ({ id, status }: { id: number; status: TaskStatus }) =>
      tasksApi.update(id, { status }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tasks'] }),
    onError: (error: unknown) => toast.error(getApiErrorMessage(error, 'Failed to update task')),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => tasksApi.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tasks'] });
      toast.success('Task deleted');
    },
    onError: (error: unknown) => toast.error(getApiErrorMessage(error, 'Failed to delete task')),
  });

  const filters: { label: string; value: TaskStatus | undefined }[] = [
    { label: 'All', value: undefined },
    { label: 'Todo', value: 'todo' },
    { label: 'In Progress', value: 'in_progress' },
    { label: 'Completed', value: 'completed' },
  ];

  return (
    <div className="h-full flex flex-col p-6 max-w-2xl mx-auto w-full">
      <h2 className="text-lg font-semibold text-gray-800 mb-4">My Tasks</h2>

      {/* Add Task */}
      <div className="flex gap-2 mb-6">
        <input
          type="text"
          value={newTitle}
          onChange={e => setNewTitle(e.target.value)}
          onKeyDown={e =>
            e.key === 'Enter' && newTitle.trim() && createMutation.mutate(newTitle.trim())
          }
          placeholder="Add a new task..."
          className="flex-1 border border-gray-300 rounded-lg px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
        />
        <button
          onClick={() => newTitle.trim() && createMutation.mutate(newTitle.trim())}
          disabled={!newTitle.trim() || createMutation.isPending}
          className="px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50 flex items-center gap-1"
        >
          <Plus size={16} /> Add
        </button>
      </div>

      {/* Filter */}
      <div className="flex gap-2 mb-4 text-sm">
        {filters.map(f => (
          <button
            key={f.label}
            onClick={() => setFilter(f.value)}
            className={clsx(
              'px-3 py-1 rounded-full border transition-colors',
              filter === f.value
                ? 'bg-indigo-600 text-white border-indigo-600'
                : 'text-gray-500 border-gray-300 hover:border-indigo-400',
            )}
          >
            {f.label}
          </button>
        ))}
      </div>

      {/* Task List */}
      {isLoading ? (
        <div className="flex justify-center mt-10">
          <Loader2 className="animate-spin text-indigo-500" />
        </div>
      ) : tasks.length === 0 ? (
        <p className="text-center text-gray-400 mt-10">No tasks yet. Add one above!</p>
      ) : (
        <ul className="space-y-2">
          {tasks.map(task => (
            <li
              key={task.id}
              className="bg-white border border-gray-200 rounded-xl p-4 flex items-center gap-3 hover:shadow-sm transition-shadow"
            >
              <button
                onClick={() =>
                  toggleMutation.mutate({
                    id: task.id,
                    status: task.status === 'completed' ? 'todo' : 'completed',
                  })
                }
              >
                {task.status === 'completed' ? (
                  <CheckCircle size={20} className="text-green-500" />
                ) : (
                  <Circle size={20} className="text-gray-400" />
                )}
              </button>
              <div className="flex-1 min-w-0">
                <p
                  className={clsx(
                    'text-sm font-medium text-gray-800 truncate',
                    task.status === 'completed' && 'line-through text-gray-400',
                  )}
                >
                  {task.title}
                </p>
                {task.due_date && (
                  <p className="text-xs text-gray-400 mt-0.5">
                    Due: {new Date(task.due_date).toLocaleDateString()}
                  </p>
                )}
              </div>
              <span
                className={clsx(
                  'text-xs px-2 py-0.5 rounded-full font-medium',
                  PRIORITY_COLORS[task.priority],
                )}
              >
                {task.priority}
              </span>
              <button
                onClick={() => deleteMutation.mutate(task.id)}
                className="text-gray-400 hover:text-red-500 transition-colors"
              >
                <Trash2 size={16} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
