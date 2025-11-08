import { useState, useRef, useEffect } from "react";

function App() {
  const [messages, setMessages] = useState([
    { from: "bot", text: "Welcome! Let's get started. What is your name?" }
  ]);
  const [input, setInput] = useState("");
  const [pan, setPan] = useState("");
  const [panResult, setPanResult] = useState(null);
  const chatContainer = useRef(null);
  const user_id = "demo-user";

  useEffect(() => {
    if (chatContainer.current) {
      chatContainer.current.scrollTop = chatContainer.current.scrollHeight;
    }
  }, [messages]);

  const sendMessage = async (e) => {
    e.preventDefault();
    if (!input.trim()) return;
    const userMsg = input;
    setMessages((prev) => [...prev, { from: "user", text: userMsg }]);
    setInput("");
    try {
      const res = await fetch("http://localhost:8000/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: userMsg, user_id })
      });
      if (!res.ok) throw new Error("Network error");
      const data = await res.json();
      setMessages((prev) => [...prev, { from: "bot", text: data.message }]);
    } catch (error) {
      setMessages((prev) => [
        ...prev,
        { from: "bot", text: "Error contacting chatbot." }
      ]);
    }
  };

  // ✅ PAN Verification Function
  const verifyPAN = async () => {
    if (!pan.trim()) return alert("Please enter a PAN number.");
    try {
      const res = await fetch("http://localhost:8000/verify-pan", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pan_number: pan })
      });
      const data = await res.json();
      setPanResult(data);
    } catch (err) {
      setPanResult({ success: false, message: "Server error" });
    }
  };

  return (
    <div className="bg-gray-100 min-h-screen flex flex-col items-center justify-center p-4">
      {/* Chatbot Section */}
      <div
        className="w-full max-w-md bg-white rounded-xl shadow-lg flex flex-col"
        style={{ height: "650px" }}
      >
        <div className="bg-blue-600 text-white text-xl font-bold px-6 py-4 rounded-t-xl">
          Supplier Onboarding Chatbot
        </div>

        {/* Chat Window */}
        <div
          ref={chatContainer}
          className="flex-1 overflow-y-auto p-4 space-y-3 bg-gray-50"
        >
          {messages.map((msg, i) => (
            <div
              key={i}
              className={msg.from === "user" ? "flex justify-end" : "flex justify-start"}
            >
              <div
                className={
                  (msg.from === "user"
                    ? "bg-blue-500 text-white rounded-l-2xl rounded-br-2xl"
                    : "bg-gray-300 text-gray-800 rounded-r-2xl rounded-bl-2xl") +
                  " px-4 py-2 max-w-xs whitespace-pre-line"
                }
              >
                {msg.text}
              </div>
            </div>
          ))}
        </div>

        {/* Input Section */}
        <form
          className="flex items-center gap-2 border-t px-4 py-3 bg-white rounded-b-xl"
          onSubmit={sendMessage}
        >
          <input
            className="flex-1 border border-gray-300 rounded-lg px-3 py-2 focus:outline-none focus:ring focus:ring-blue-200"
            type="text"
            value={input}
            placeholder="Type your message..."
            onChange={(e) => setInput(e.target.value)}
            autoFocus
          />
          <button
            className="bg-blue-600 hover:bg-blue-700 text-white font-semibold px-4 py-2 rounded-lg transition"
            type="submit"
          >
            Send
          </button>
        </form>
      </div>

      {/* PAN Verification Section */}
      <div className="w-full max-w-md mt-6 bg-white rounded-xl shadow-lg p-4">
        <h2 className="text-lg font-semibold mb-3 text-center text-blue-700">
          🔍 PAN Card Verification
        </h2>
        <div className="flex gap-2 mb-3">
          <input
            type="text"
            value={pan}
            onChange={(e) => {
              setPan(e.target.value);
              setPanResult(null); // Clear previous result on input change
            }}
            placeholder="Enter PAN Number (e.g. ABCDE1234F)"
            className="flex-1 border border-gray-300 rounded-lg px-3 py-2 focus:outline-none focus:ring focus:ring-blue-200"
          />
          <button
            onClick={verifyPAN}
            className="bg-green-600 hover:bg-green-700 text-white font-semibold px-4 py-2 rounded-lg transition"
          >
            Verify
          </button>
        </div>

        {/* PAN Result Display */}
        {panResult && (
          <div
            className={`p-3 rounded-lg text-sm ${
              panResult.success
                ? "bg-green-100 text-green-800"
                : "bg-red-100 text-red-800"
            }`}
          >
            {panResult.success ? (
              <>
                ✅ <strong>PAN Verified!</strong>
                <br />
                <strong>PAN:</strong> {panResult.pan_number}
                <br />
                <strong>Message:</strong> {panResult.message}
              </>
            ) : (
              <>
                ❌ <strong>Verification Failed:</strong> {panResult.message}
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export default App;
