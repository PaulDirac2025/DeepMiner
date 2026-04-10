import { FileText } from 'lucide-react';
import { cn } from '../utils/cn';

export function ReferenceCard({ reference }) {
  return (
    <div className="bg-gray-50 border border-gray-200 rounded-lg p-4 mb-3 hover:shadow-md transition-shadow">
      <div className="flex items-start gap-2 mb-2">
        <FileText className="w-4 h-4 text-blue-600 mt-0.5 flex-shrink-0" />
        <div className="flex-1 min-w-0">
          <h4 className="text-sm font-semibold text-gray-900 mb-1 line-clamp-2">
            {reference.paper_name}
          </h4>
          {reference.title && reference.title !== reference.paper_name && (
            <p className="text-xs text-gray-600 mb-2">
              <span className="font-medium">标题:</span> {reference.title}
            </p>
          )}
        </div>
      </div>
      
      {reference.text && (
        <div className="bg-white border border-gray-100 rounded p-2 mb-2">
          <p className="text-sm text-gray-700 leading-relaxed">
            "{reference.text}"
          </p>
        </div>
      )}
      
      {reference.paper_path && (
        <p className="text-xs text-blue-600 hover:text-blue-800 cursor-pointer truncate">
          📎 来源: {reference.paper_path}
        </p>
      )}
      
      {reference.paper_image && (
        <p className="text-xs text-gray-500 mt-1">
          🖼️ {reference.paper_image}
        </p>
      )}
    </div>
  );
}
