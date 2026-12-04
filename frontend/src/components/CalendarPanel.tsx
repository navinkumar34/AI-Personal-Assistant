import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Plus, Trash2, Calendar, Loader2, Clock, Users } from 'lucide-react';
import toast from 'react-hot-toast';
import { calendarApi, getApiErrorMessage, type CalendarEvent } from '../api/client';

interface EventForm {
  title: string;
  date: string;
  time: string;
  duration_minutes: number;
  description: string;
  attendees: string;
}

const INITIAL_FORM: EventForm = {
  title: '',
  date: '',
  time: '',
  duration_minutes: 60,
  description: '',
  attendees: '',
};

export default function CalendarPanel() {
  const queryClient = useQueryClient();
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState<EventForm>(INITIAL_FORM);

  const { data: events = [], isLoading } = useQuery({
    queryKey: ['calendar'],
    queryFn: async () => {
      const response = await calendarApi.getAll(14);
      // The backend currently applies an upper date bound but does not exclude
      // old events, so filter past dates in the UI.
      const today = new Date();
      today.setHours(0, 0, 0, 0);
      return response.data.filter(event => new Date(`${event.date}T00:00:00`) >= today)
        .sort((a, b) => `${a.date}T${a.time}`.localeCompare(`${b.date}T${b.time}`));
    },
  });

  const createMutation = useMutation({
    mutationFn: () =>
      calendarApi.create({
        title: form.title,
        date: form.date,
        time: form.time,
        duration_minutes: form.duration_minutes,
        description: form.description || undefined,
        attendees: form.attendees
          ? form.attendees.split(',').map(a => a.trim()).filter(Boolean)
          : undefined,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
      setShowForm(false);
      setForm(INITIAL_FORM);
      toast.success('Event scheduled!');
    },
    onError: (err: unknown) => {
      const msg = getApiErrorMessage(err, 'Failed to create event');
      toast.error(msg);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => calendarApi.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['calendar'] });
      toast.success('Event deleted');
    },
    onError: (error: unknown) => toast.error(getApiErrorMessage(error, 'Failed to delete event')),
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.title || !form.date || !form.time) {
      toast.error('Title, date and time are required');
      return;
    }
    createMutation.mutate();
  };

  const setField = <K extends keyof EventForm>(key: K, value: EventForm[K]) =>
    setForm(f => ({ ...f, [key]: value }));

  return (
    <div className="h-full overflow-y-auto p-6 max-w-3xl mx-auto w-full">
      <div className="flex items-center justify-between mb-6">
        <h2 className="text-lg font-semibold text-gray-800">Calendar</h2>
        <button
          onClick={() => setShowForm(v => !v)}
          className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700"
        >
          <Plus size={16} /> New Event
        </button>
      </div>

      {/* Create event form */}
      {showForm && (
        <form
          onSubmit={handleSubmit}
          className="bg-white border border-gray-200 rounded-xl p-5 mb-6 space-y-3"
        >
          <h3 className="font-medium text-gray-700 mb-2">Schedule Event</h3>

          <input
            type="text"
            placeholder="Event title *"
            value={form.title}
            onChange={e => setField('title', e.target.value)}
            className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            required
          />

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs text-gray-500 block mb-1">Date *</label>
              <input
                type="date"
                value={form.date}
                onChange={e => setField('date', e.target.value)}
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                required
              />
            </div>
            <div>
              <label className="text-xs text-gray-500 block mb-1">Time *</label>
              <input
                type="time"
                value={form.time}
                onChange={e => setField('time', e.target.value)}
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                required
              />
            </div>
          </div>

          <div>
            <label className="text-xs text-gray-500 block mb-1">Duration (minutes)</label>
            <select
              value={form.duration_minutes}
              onChange={e => setField('duration_minutes', Number(e.target.value))}
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              {[15, 30, 45, 60, 90, 120].map(m => (
                <option key={m} value={m}>{m} min</option>
              ))}
            </select>
          </div>

          <input
            type="text"
            placeholder="Description (optional)"
            value={form.description}
            onChange={e => setField('description', e.target.value)}
            className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />

          <input
            type="text"
            placeholder="Attendees (comma-separated, optional)"
            value={form.attendees}
            onChange={e => setField('attendees', e.target.value)}
            className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />

          <div className="flex gap-2 pt-1">
            <button
              type="submit"
              disabled={createMutation.isPending}
              className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700 disabled:opacity-50 flex items-center gap-1"
            >
              {createMutation.isPending
                ? <Loader2 size={14} className="animate-spin" />
                : <Calendar size={14} />}
              Schedule
            </button>
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="px-4 py-2 border border-gray-300 text-gray-600 rounded-lg text-sm hover:bg-gray-50"
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {/* Event list */}
      {isLoading ? (
        <div className="flex justify-center mt-10">
          <Loader2 className="animate-spin text-indigo-500" />
        </div>
      ) : events.length === 0 ? (
        <div className="text-center text-gray-400 mt-16">
          <Calendar size={40} className="mx-auto mb-3 text-indigo-200" />
          <p className="font-medium">No upcoming events</p>
          <p className="text-sm mt-1">Click "New Event" or ask the AI assistant to schedule one</p>
        </div>
      ) : (
        <ul className="space-y-3">
          {events.map((ev: CalendarEvent) => (
            <li
              key={ev.id}
              className="bg-white border border-gray-200 rounded-xl p-4 flex gap-4 hover:shadow-sm transition-shadow"
            >
              {/* Date badge */}
              <div className="flex-shrink-0 w-14 text-center">
                <p className="text-xs text-gray-400">
                  {new Date(ev.date + 'T00:00:00').toLocaleDateString('en-US', { month: 'short' })}
                </p>
                <p className="text-2xl font-bold text-indigo-600 leading-none">
                  {new Date(ev.date + 'T00:00:00').getDate()}
                </p>
              </div>

              {/* Details */}
              <div className="flex-1 min-w-0">
                <p className="font-medium text-gray-800 text-sm truncate">{ev.title}</p>
                <div className="flex items-center gap-3 mt-1 text-xs text-gray-500">
                  <span className="flex items-center gap-1">
                    <Clock size={12} />{ev.time} &middot; {ev.duration_minutes} min
                  </span>
                  {ev.attendees && ev.attendees.length > 0 && (
                    <span className="flex items-center gap-1">
                      <Users size={12} />{ev.attendees.join(', ')}
                    </span>
                  )}
                </div>
                {ev.description && (
                  <p className="text-xs text-gray-400 mt-1 truncate">{ev.description}</p>
                )}
              </div>

              {/* Delete */}
              <button
                onClick={() => deleteMutation.mutate(ev.id)}
                disabled={deleteMutation.isPending}
                className="text-gray-400 hover:text-red-500 transition-colors flex-shrink-0"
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
