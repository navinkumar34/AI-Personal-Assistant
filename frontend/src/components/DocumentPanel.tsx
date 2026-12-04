import { useRef, useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Upload, Trash2, FileText, Loader2, Search } from 'lucide-react';
import toast from 'react-hot-toast';
import { documentsApi, getApiErrorMessage, type SearchResultItem } from '../api/client';

export default function DocumentPanel() {
  const fileRef = useRef<HTMLInputElement>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<SearchResultItem[]>([]);
  const [searching, setSearching] = useState(false);
  const queryClient = useQueryClient();

  const { data: documents = [], isLoading, isError, refetch } = useQuery({
    queryKey: ['documents'],
    queryFn: () => documentsApi.getAll().then(response => response.data),
  });

  const uploadMutation = useMutation({
    mutationFn: (file: File) => documentsApi.upload(file),
    onSuccess: response => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
      toast.success(`"${response.data.filename}" uploaded and indexed.`);
    },
    onError: error => toast.error(getApiErrorMessage(error, 'Document upload failed.')),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => documentsApi.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
      toast.success('Document deleted.');
    },
    onError: error => toast.error(getApiErrorMessage(error, 'Failed to delete document.')),
  });

  const handleSearch = async () => {
    if (!searchQuery.trim() || searching) return;
    setSearching(true);
    try {
      const response = await documentsApi.search(searchQuery.trim());
      setSearchResults(response.data);
      if (response.data.length === 0) toast('No matching document chunks found.');
    } catch (error) {
      toast.error(getApiErrorMessage(error, 'Document search failed.'));
    } finally {
      setSearching(false);
    }
  };

  return (
    <div className="h-full overflow-y-auto p-6 max-w-3xl mx-auto w-full">
      <h2 className="text-lg font-semibold text-gray-800 mb-4">Documents</h2>

      <button
        type="button"
        onClick={() => fileRef.current?.click()}
        disabled={uploadMutation.isPending}
        className="w-full border-2 border-dashed border-indigo-300 rounded-xl p-8 text-center cursor-pointer hover:bg-indigo-50 transition-colors mb-6 disabled:opacity-50"
      >
        {uploadMutation.isPending
          ? <Loader2 className="mx-auto animate-spin text-indigo-500 mb-2" />
          : <Upload className="mx-auto text-indigo-400 mb-2" size={32} />}
        <p className="text-sm text-gray-600 font-medium">Click to upload a document</p>
        <p className="text-xs text-gray-400 mt-1">PDF, TXT, Markdown supported (max size depends on backend configuration)</p>
      </button>
      <input
        ref={fileRef}
        type="file"
        accept=".pdf,.txt,.md,.markdown"
        className="hidden"
        onChange={event => {
          const file = event.target.files?.[0];
          if (file) uploadMutation.mutate(file);
          event.target.value = '';
        }}
      />

      <div className="mb-6">
        <div className="flex gap-2">
          <input
            type="text"
            value={searchQuery}
            onChange={event => setSearchQuery(event.target.value)}
            onKeyDown={event => {
              if (event.key === 'Enter') void handleSearch();
            }}
            placeholder="Search your documents semantically..."
            className="flex-1 border border-gray-300 rounded-lg px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
          <button
            onClick={() => void handleSearch()}
            disabled={!searchQuery.trim() || searching}
            className="px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 flex items-center gap-1 text-sm disabled:opacity-50"
          >
            {searching ? <Loader2 size={16} className="animate-spin" /> : <Search size={16} />}
            Search
          </button>
        </div>
        {searchResults.length > 0 && (
          <div className="mt-3 space-y-2">
            {searchResults.map((result, index) => (
              <div key={`${index}-${result.score}`} className="bg-indigo-50 rounded-lg p-3 text-sm">
                <p className="text-gray-800 whitespace-pre-wrap">{result.text}</p>
                <p className="text-xs text-indigo-500 mt-2">
                  Similarity score: {Number(result.score).toFixed(3)}
                  {typeof result.metadata?.source_file === 'string'
                    ? ` · ${result.metadata.source_file}`
                    : ''}
                </p>
              </div>
            ))}
          </div>
        )}
      </div>

      {isLoading ? (
        <div className="flex justify-center mt-6"><Loader2 className="animate-spin text-indigo-500" /></div>
      ) : isError ? (
        <div className="text-center text-sm text-red-500 mt-6">
          Could not load documents. <button className="underline" onClick={() => void refetch()}>Retry</button>
        </div>
      ) : documents.length === 0 ? (
        <p className="text-center text-gray-400 mt-6">No documents uploaded yet.</p>
      ) : (
        <ul className="space-y-2">
          {documents.map(document => (
            <li key={document.id} className="bg-white border border-gray-200 rounded-xl p-4 flex items-center gap-3">
              <FileText size={20} className="text-indigo-400 flex-shrink-0" />
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-gray-800 truncate">{document.filename}</p>
                <p className="text-xs text-gray-400">
                  {document.chunk_count} chunks · {(document.file_size / 1024).toFixed(1)} KB
                </p>
              </div>
              <button
                onClick={() => deleteMutation.mutate(document.id)}
                disabled={deleteMutation.isPending}
                aria-label={`Delete ${document.filename}`}
                className="text-gray-400 hover:text-red-500 transition-colors disabled:opacity-50"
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
