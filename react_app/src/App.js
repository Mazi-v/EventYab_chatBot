import React from "react";
import ChatBot from "./ChatBot";
import "./App.css";

function App() {
  return (
    <div className="App">
      <header className="App-header">
        <h1>EventYab</h1>

        <div
          style={{
            padding: "20px",
            backgroundColor: "#f0f0f0",
            borderRadius: "8px",
          }}
        >
          <h3
            style={{
              color: "black",
              fontSize: "20px",
            }}
          >
            Navigation:
          </h3>
          <br />
          <a href="/page1">Page 1</a>
          <br />
          <a href="/page2">Page 2</a>
          <br />
          <a href="/page3">Page 3</a>
        </div>
      </header>

      <ChatBot />
    </div>
  );
}

export default App;
