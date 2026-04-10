import { useState } from 'react';
import { ChevronDown, ChevronUp, Database } from 'lucide-react';
import { cn } from '../utils/cn';

export function SQLPanel({ sql }) {
  const [isExpanded, setIsExpanded] = useState(false);

  if (!sql || sql === '无' || sql === 'null') {
    return (
      <div className="mt-3 flex items-center gap-2 text-sm text-gray-500">
        <Database className="w-4 h-4" />
        <span>SQL: —</span>
      </div>
    );
  }

  return (
    <div className="mt-3 border border-gray-200 rounded-lg overflow-hidden">
      <button
        onClick={() => setIsExpanded(!isExpanded)}
        className="w-full px-4 py-2 bg-gray-50 hover:bg-gray-100 flex items-center justify-between transition-colors"
      >
        <div className="flex items-center gap-2 text-sm font-medium text-gray-700">
          <Database className="w-4 h-4" />
          <span>SQL 查询语句</span>
        </div>
        {isExpanded ? (
          <ChevronUp className="w-4 h-4 text-gray-500" />
        ) : (
          <ChevronDown className="w-4 h-4 text-gray-500" />
        )}
      </button>
      
      {isExpanded && (
        <div className="p-4 bg-gray-900">
          <pre className="text-sm text-green-400 overflow-x-auto whitespace-pre-wrap">
            {sql}
          </pre>
        </div>
      )}
    </div>
  );
}
