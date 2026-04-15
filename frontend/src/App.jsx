import React, { useState } from 'react';
import './App.css';

function App() {
  const [selectedFile, setSelectedFile] = useState(null);
  const [extractedText, setExtractedText] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleFileChange = (event) => {
    setSelectedFile(event.target.files[0]);
    setExtractedText('');
    setError('');
  };

  const handleUpload = async () => {
    if (!selectedFile) {
      setError('Please select a file first.');
      return;
    }

    setLoading(true);
    setError('');

    const formData = new FormData();
    formData.append('file', selectedFile);

    try {
      const response = await fetch('/api/upload-docx/', {
        method: 'POST',
        body: formData,
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      if (data.error) {
        setError(data.error);
        setExtractedText('');
      } else {
        setExtractedText(data.content);
      }
    } catch (e) {
      setError(`Failed to upload file: ${e.message}`);
      setExtractedText('');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="App">
      <header className="App-header">
        <h1>AI Client Brief to Dev-Ready Tasks Converter</h1>
        <input type="file" accept=".docx" onChange={handleFileChange} />
        <button onClick={handleUpload} disabled={!selectedFile || loading}>
          {loading ? 'Uploading...' : 'Upload & Convert'}
        </button>
        {error && <p style={{ color: 'red' }}>{error}</p>}
        {extractedText && (
          <div className="extracted-text-container">
            <h2>Extracted Text:</h2>
            <p>{extractedText}</p>
          </div>
        )}
      </header>
    </div>
  );
}

export default App;
