import { useState, useEffect, useCallback } from 'react';
import { Sidebar } from './components/Sidebar';
import { ChatArea } from './components/ChatArea';
import { QuestionInput } from './components/QuestionInput';

const API_BASE = '';

function App() {
  const [conversations, setConversations] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [currentTurns, setCurrentTurns] = useState([]);

  const fetchConversations = useCallback(async () => {
    try {
      setLoading(true);
      const response = await fetch(`${API_BASE}/api/conversations`);
      if (!response.ok) throw new Error('Failed to fetch conversations');
      const data = await response.json();
      setConversations(data);
      if (data.length > 0 && !selectedId) {
        setSelectedId(data[0].question_id);
        setCurrentTurns(data[0].turns || []);
      }
    } catch (err) {
      setError(err.message);
      console.error('Error fetching conversations:', err);
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  useEffect(() => {
    fetchConversations();
  }, [fetchConversations]);

  const handleAskQuestion = async (question, task = 3) => {
    try {
      setLoading(true);
      setError(null);

      const questionId = selectedId || `USER${Date.now()}`;
      const historyTurns = currentTurns.map(turn => ({
        question: turn.question
      }));

      const response = await fetch(`${API_BASE}/api/ask`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          question,
          question_id: questionId,
          task,
          turns: historyTurns,
        }),
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.detail || 'Failed to get answer');
      }

      const newConversation = await response.json();

      setConversations(prev => {
        const existing = prev.findIndex(c => c.question_id === newConversation.question_id);
        if (existing >= 0) {
          const updated = [...prev];
          updated[existing] = newConversation;
          return updated;
        }
        return [newConversation, ...prev];
      });

      setSelectedId(newConversation.question_id);
      setCurrentTurns(newConversation.turns || []);
    } catch (err) {
      setError(err.message);
      console.error('Error asking question:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleSelectConversation = (id) => {
    setSelectedId(id);
    const conv = conversations.find(c => c.question_id === id);
    setCurrentTurns(conv?.turns || []);
  };

  const handleNewConversation = () => {
    const newId = `USER${Date.now()}`;
    setSelectedId(newId);
    setCurrentTurns([]);
  };

  const selectedConversation = conversations.find(c => c.question_id === selectedId);

  return (
    <div className="h-screen flex bg-gray-50">
      <Sidebar
        conversations={conversations}
        selectedId={selectedId}
        onSelect={handleSelectConversation}
        onRefresh={fetchConversations}
        onNewChat={handleNewConversation}
      />
      
      <div className="flex-1 flex flex-col">
        <ChatArea 
          conversation={selectedConversation} 
          apiBase={API_BASE}
          loading={loading}
        />
        
        <QuestionInput 
          onSubmit={handleAskQuestion} 
          loading={loading}
        />
        
        {error && (
          <div className="mx-4 mb-4 p-4 bg-red-50 border border-red-200 rounded-lg">
            <p className="text-sm text-red-600">{error}</p>
            <button 
              onClick={() => setError(null)}
              className="mt-2 text-xs text-red-500 hover:text-red-700"
            >
              关闭
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

export default App;
