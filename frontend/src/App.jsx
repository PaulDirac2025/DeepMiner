import { useState, useEffect } from 'react';
import { Sidebar } from './components/Sidebar';
import { ChatArea } from './components/ChatArea';
import mockData from './mock_data/mock_data.json';

function App() {
  const [conversations, setConversations] = useState([]);
  const [selectedId, setSelectedId] = useState(null);

  useEffect(() => {
    setConversations(mockData.conversations);
    if (mockData.conversations.length > 0) {
      setSelectedId(mockData.conversations[0].question_id);
    }
  }, []);

  const selectedConversation = conversations.find(
    (conv) => conv.question_id === selectedId
  );

  return (
      <div className="h-screen flex bg-gray-100">
        <Sidebar
          conversations={conversations}
          selectedId={selectedId}
          onSelect={setSelectedId}
        />
        <ChatArea conversation={selectedConversation} />
      </div>
  );
}

export default App;
