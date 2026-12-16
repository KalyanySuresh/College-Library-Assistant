const chatForm = document.querySelector("#chat-form");
const chatInput = document.querySelector("#chat-input");
const sendButton = document.querySelector("#send-button");
const departmentFilter = document.querySelector("#department-filter");
const resultsList = document.querySelector("#results-list");
const resultCount = document.querySelector("#result-count");
const messages = document.querySelector("#messages");
const suggestions = document.querySelector("#suggestions");
const clearButton = document.querySelector("#clear-chat");
const initialEmptyState = document.querySelector("#empty-state")?.cloneNode(true);

let searchTimer;
let searchSequence = 0;
let chatSequence = 0;
let chatBusy = false;
let activeChatController;

const detailFields = [
  ["Subject / Specialization", "Subject"],
  ["Publisher", "Publisher"],
  ["Edition", "Edition"],
  ["ISBN", "ISBN"],
  ["Book Type", "Book type"],
];

function addMessage(text, kind) {
  const message = document.createElement("div");
  message.className = kind === "user" ? "user-message" : "assistant-message";
  message.textContent = text;
  messages.append(message);
  messages.scrollTop = messages.scrollHeight;
  return message;
}

function renderBooks(books) {
  resultsList.replaceChildren();
  if (!books.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.innerHTML = `
      <div class="empty-illustration"><span class="book-glow"></span>
        <svg viewBox="0 0 48 48" fill="none" aria-hidden="true">
          <path d="M8 12.5c6.1-2.4 11.4-1.5 16 1.8v22c-4.6-3.3-9.9-4.2-16-1.8v-22Zm32 0c-6.1-2.4-11.4-1.5-16 1.8v22c4.6-3.3 9.9-4.2 16-1.8v-22Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/>
          <path d="M14 19h4m-4 5h4m12-5h4m-4 5h4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>
        </svg>
      </div>
      <h3>No matching recommendations</h3>
      <p>Try a different spelling, author, subject, or department to explore the supplied book lists.</p>
      <span class="empty-hint">Only the uploaded department records are searched</span>`;
    resultsList.append(empty);
    return;
  }

  const fragment = document.createDocumentFragment();
  books.forEach((book, index) => {
    const card = document.createElement("article");
    card.className = "book-card";
    card.style.animationDelay = `${Math.min(index, 8) * 25}ms`;

    const top = document.createElement("div");
    top.className = "book-card-top";
    const title = document.createElement("h3");
    title.textContent = book["Book Title"];
    const number = document.createElement("span");
    number.className = "book-number";
    number.textContent = `NO. ${book["Book Number"]}`;
    top.append(title, number);

    const author = document.createElement("p");
    author.className = "book-author";
    author.textContent = book["Author Name"];
    const department = document.createElement("span");
    department.className = "book-department";
    department.textContent = book.Department;

    const details = document.createElement("div");
    details.className = "book-details";
    detailFields.forEach(([field, label]) => {
      const item = document.createElement("div");
      item.className = "detail-item";
      const caption = document.createElement("span");
      caption.textContent = label;
      const value = document.createElement("strong");
      value.textContent = book[field] || "Not verified";
      item.append(caption, value);
      details.append(item);
    });
    card.append(top, author, department, details);
    fragment.append(card);
  });
  resultsList.append(fragment);
}

function renderDepartments(departments) {
  resultsList.replaceChildren();
  const list = document.createElement("div");
  list.className = "department-chips";
  departments.forEach((department) => {
    const chip = document.createElement("span");
    chip.className = "department-chip";
    chip.textContent = department;
    list.append(chip);
  });
  resultsList.append(list);
}

function resetResults() {
  if (initialEmptyState) resultsList.replaceChildren(initialEmptyState.cloneNode(true));
  else resultsList.replaceChildren();
}

function updateCount(count) {
  resultCount.textContent = count ? `${count} ${count === 1 ? "match" : "matches"}` : "No matches";
}

function showError(error) {
  resultsList.replaceChildren();
  const box = document.createElement("div");
  box.className = "empty-state";
  const heading = document.createElement("h3");
  heading.textContent = "Search is unavailable";
  const text = document.createElement("p");
  text.textContent = error;
  box.append(heading, text);
  resultsList.append(box);
  resultCount.textContent = "Error";
}

async function instantSearch() {
  const sequence = ++searchSequence;
  const query = chatInput.value.trim();
  const department = departmentFilter.value;
  if (!query && !department) {
    resetResults();
    resultCount.textContent = "Start exploring";
    return;
  }
  try {
    const params = new URLSearchParams({ q: query, department });
    const response = await fetch(`/api/search?${params}`);
    const data = await response.json();
    if (sequence !== searchSequence) return;
    if (!response.ok) throw new Error(data.error || "Could not search the library.");
    updateCount(data.count);
    renderBooks(data.books);
  } catch (error) {
    if (sequence === searchSequence) showError(error.message);
  }
}

function scheduleSearch() {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(instantSearch, 180);
}

function showTyping() {
  const bubble = document.createElement("div");
  bubble.className = "assistant-message";
  bubble.innerHTML = '<div class="typing-indicator" aria-label="Searching"><span></span><span></span><span></span></div>';
  messages.append(bubble);
  messages.scrollTop = messages.scrollHeight;
  return bubble;
}

function setSuggestions(items) {
  suggestions.replaceChildren();
  items.forEach((text) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "suggestion-chip";
    button.textContent = text;
    suggestions.append(button);
  });
}

async function sendMessage(message) {
  const text = message.trim();
  if (!text || chatBusy) return;
  chatBusy = true;
  const sequence = ++chatSequence;
  activeChatController = new AbortController();
  sendButton.disabled = true;
  addMessage(text, "user");
  chatInput.value = text;
  const typingBubble = showTyping();
  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, department: departmentFilter.value }),
      signal: activeChatController.signal,
    });
    const data = await response.json();
    typingBubble.remove();
    if (sequence !== chatSequence) return;
    if (!response.ok) throw new Error(data.error || "The library assistant could not process that request.");

    const answer = addMessage(data.message, "assistant");
    if (data.clarification) answer.classList.add("clarification-message");
    if (data.departments) {
      resultCount.textContent = `${data.departments.length} departments`;
    } else {
      updateCount(data.count);
    }
    if (data.books?.length) renderBooks(data.books);
    else if (data.departments) renderDepartments(data.departments);
    else renderBooks([]);
    if (data.suggestions?.length) setSuggestions(data.suggestions);
  } catch (error) {
    typingBubble.remove();
    if (error.name !== "AbortError" && sequence === chatSequence) {
      addMessage(error.message, "assistant").classList.add("error-message");
      showError(error.message);
    }
  } finally {
    if (sequence === chatSequence) {
      chatBusy = false;
      sendButton.disabled = false;
      chatInput.focus();
    }
  }
}

chatForm.addEventListener("submit", (event) => {
  event.preventDefault();
  sendMessage(chatInput.value);
});

chatInput.addEventListener("input", scheduleSearch);
departmentFilter.addEventListener("change", scheduleSearch);

suggestions.addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (button) sendMessage(button.textContent);
});

clearButton.addEventListener("click", () => {
  clearTimeout(searchTimer);
  searchSequence += 1;
  chatSequence += 1;
  activeChatController?.abort();
  chatBusy = false;
  sendButton.disabled = false;
  chatInput.value = "";
  departmentFilter.value = "";
  messages.replaceChildren();
  const welcome = document.createElement("div");
  welcome.className = "welcome-message";
  welcome.innerHTML = `
    <span class="welcome-time">JUST NOW</span>
    <p>Hello! How can I help you explore the library today?</p>
    <span class="welcome-caption">Ask about a title, author, subject, publisher, or department.</span>`;
  messages.append(welcome);
  setSuggestions([
    "Find books by department",
    "Search by author",
    "Find books by subject",
    "Explore programming books",
    "Show all departments",
  ]);
  resetResults();
  resultCount.textContent = "Start exploring";
});
