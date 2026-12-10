/* script.js - the browser side of DE Solver.

   This file does NO maths.  It only:
     1. shows one screen ("view") at a time,
     2. sends what the student types to the Flask backend,
     3. shows what the backend answers (steps, feedback, score).

   Sections:
     1. Setup and helpers
     2. Navigation between views
     3. Upload flow     (type or photo -> check text -> confirm values -> start)
     4. Practice list   (More Practice Questions)
     5. Solving session (step by step: answer, hint, next, final summary)
*/

/* ===================================================== 1. Setup and helpers */

// Backend addresses (see app.py)
const API = {
    scan: "/scan_question",
    parse: "/parse_question",
    start: "/start_solution",
    check: "/check_step",
    hint: "/get_hint",
    next: "/next_step",
    bank: "/bank"
};

// What the student is doing in the Upload view
let uploadKind = "equation";     // "equation" or "application"
let uploadMethod = "type";       // "type" or "photo"
let pendingQuestion = "";        // word problem waiting for its values to be confirmed
let pendingTopic = "";

// State of the solving session
let currentSession = null;
let currentStep = 0;
let totalSteps = 0;
let stepCompleted = false;
let hintedThisStep = false;
let stepResults = [];            // "full" | "hint" | "missed" | "unverified" | undefined, one per step
let busy = false;                // stops double clicks
let returnView = "home";         // where the Back button of the solver goes
let bankItems = null;            // practice list, loaded once

const byId = (id) => document.getElementById(id);

// Send a request and return the JSON; throw an Error with a readable message on failure.
async function sendRequest(url, options) {
    let response, data;
    try {
        response = await fetch(url, options);
        data = await response.json();
    } catch (error) {
        throw new Error("Cannot reach the server. Is 'python app.py' running?");
    }
    if (!response.ok) throw new Error(data.message || "Request failed.");
    return data;
}

function postJSON(url, body) {
    return sendRequest(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
    });
}

// Show a message at the bottom of a panel (creates the box the first time).
function notify(panelId, text, isError) {
    const panel = byId(panelId);
    let box = panel.querySelector(".message");
    if (!box) {
        box = document.createElement("div");
        panel.appendChild(box);
    }
    box.className = "message" + (isError ? " error" : "");
    box.textContent = text || "";
    box.classList.toggle("hidden", !text);
}

const show = (id) => byId(id).classList.remove("hidden");
const hide = (id) => byId(id).classList.add("hidden");

/* ============================================ 2. Navigation between views */

const VIEWS = ["home", "upload", "practice", "solve", "about"];

function showView(name) {
    VIEWS.forEach((view) => byId("view-" + view).classList.toggle("hidden", view !== name));
    document.querySelectorAll("#nav button").forEach((button) =>
        button.classList.toggle("active", button.dataset.view === name));
    if (name === "practice") loadBank();
    window.scrollTo({ top: 0, behavior: "smooth" });
}

/* ================================================================ 3. Upload */

const EXAMPLES = {
    equation: {
        label: "Your differential equation",
        example: "<strong>Examples:</strong> (2xy + 3) dx + (x^2 - 1) dy = 0 &nbsp;or&nbsp; dy/dx = (x + y)/x",
        placeholder: "Type the equation, e.g. (2xy) dx + (x^2) dy = 0"
    },
    application: {
        label: "Your question",
        example: "<strong>Example:</strong> A series RC circuit has R = 2000 ohms, C = 50 µF and a 10 V source. Find the charge after 0.5 seconds.",
        placeholder: "Type the complete question including all values and units..."
    }
};

function setKind(kind) {
    uploadKind = kind;
    byId("kind-equation").classList.toggle("on", kind === "equation");
    byId("kind-application").classList.toggle("on", kind === "application");
    byId("topicArea").classList.toggle("hidden", kind !== "application");
    byId("questionLabel").textContent = EXAMPLES[kind].label;
    byId("exampleBox").innerHTML = EXAMPLES[kind].example;
    byId("questionInput").placeholder = EXAMPLES[kind].placeholder;
    backToInput();
}

function setMethod(method) {
    uploadMethod = method;
    byId("method-type").classList.toggle("on", method === "type");
    byId("method-photo").classList.toggle("on", method === "photo");
    byId("typeArea").classList.toggle("hidden", method !== "type");
    byId("photoArea").classList.toggle("hidden", method !== "photo");
    backToInput();
}

// Return to the first panel (hides the review and values panels)
function backToInput() {
    show("inputPanel");
    hide("reviewPanel");
    hide("valuesPanel");
    notify("inputPanel", "");
}

byId("questionImage").addEventListener("change", function () {
    const file = this.files[0];
    if (!file) return;
    const preview = byId("imagePreview");
    preview.src = URL.createObjectURL(file);
    preview.style.display = "block";
});

// Typed question -> go straight on
function continueTyped() {
    const text = byId("questionInput").value.trim();
    if (!text) {
        notify("inputPanel", "Please type your question first.", true);
        return;
    }
    proceed(text, "inputPanel");
}

// Photo -> read the text, then let the student check and edit it
async function extractFromImage() {
    const file = byId("questionImage").files[0];
    if (!file) {
        notify("inputPanel", "Please choose an image first.", true);
        return;
    }
    if (busy) return;
    busy = true;
    const button = byId("extractButton");
    button.disabled = true;
    button.textContent = "Reading the image...";
    notify("inputPanel", "");
    try {
        const form = new FormData();
        form.append("image", file);
        form.append("kind", uploadKind);
        const data = await sendRequest(API.scan, { method: "POST", body: form });
        byId("reviewText").value = data.question;
        hide("inputPanel");
        show("reviewPanel");
        notify("reviewPanel", data.message, false);
    } catch (error) {
        notify("inputPanel", error.message, true);
    } finally {
        busy = false;
        button.disabled = false;
        button.textContent = "Extract the text";
    }
}

// The student confirmed the (possibly edited) extracted text
function confirmReview() {
    const text = byId("reviewText").value.trim();
    if (!text) {
        notify("reviewPanel", "The text is empty. Please type your question.", true);
        return;
    }
    proceed(text, "reviewPanel");
}

// Equation -> start solving.  Word problem -> find the values first.
async function proceed(text, panelId) {
    if (busy) return;
    if (uploadKind === "equation") {
        await startSession({ solver_type: "equation", question: text }, panelId, "upload");
        return;
    }
    busy = true;
    try {
        const data = await postJSON(API.parse, { question: text, topic: byId("uploadTopic").value });
        if (data.needs_topic) {
            backToInput();
            notify("inputPanel", data.message, true);
            byId("uploadTopic").focus();
            return;
        }
        pendingQuestion = text;
        pendingTopic = data.topic;
        showValuesForm(data);
    } catch (error) {
        notify(panelId, error.message, true);
    } finally {
        busy = false;
    }
}

// Editable form with the numbers found in the question
function showValuesForm(data) {
    byId("valuesTitle").textContent = "Confirm the values - " + data.topic_name;
    const grid = byId("valuesGrid");
    grid.innerHTML = "";
    data.fields.forEach((field) => {
        const wrapper = document.createElement("div");
        wrapper.className = "field" + (field.value === null ? " missing" : "");
        const label = document.createElement("label");
        label.textContent = field.label + (field.unit ? " (" + field.unit + ")" : "");
        const input = document.createElement("input");
        input.type = "text";
        input.inputMode = "decimal";
        input.dataset.name = field.name;
        input.value = field.value === null ? "" : field.value;
        input.placeholder = field.value === null ? "not found - type it" : "";
        wrapper.append(label, input);
        grid.appendChild(wrapper);
    });
    hide("inputPanel");
    hide("reviewPanel");
    show("valuesPanel");
    notify("valuesPanel", "");
}

async function startFromValues() {
    const values = {};
    for (const input of byId("valuesGrid").querySelectorAll("input")) {
        const number = Number(input.value.trim());
        if (input.value.trim() === "" || Number.isNaN(number)) {
            notify("valuesPanel", "Please enter a number for every box (numbers only, no units).", true);
            input.focus();
            return;
        }
        values[input.dataset.name] = number;
    }
    await startSession({ solver_type: "application", topic: pendingTopic,
                         question: pendingQuestion, values }, "valuesPanel", "upload");
}

/* ========================================================= 4. Practice list */

async function loadBank() {
    if (bankItems) return;
    try {
        const data = await sendRequest(API.bank);
        bankItems = data.items;
        renderBank();
    } catch (error) {
        byId("bankList").textContent = error.message;
    }
}

function renderBank() {
    if (!bankItems) return;
    const category = byId("filterCategory").value;
    const topic = byId("filterTopic").value;
    const level = byId("filterLevel").value;
    const list = byId("bankList");
    list.innerHTML = "";
    const chosen = bankItems.filter((item) =>
        (category === "all" || item.category === category) &&
        (topic === "all" || item.topic === topic) &&
        (level === "all" || item.level === level));
    if (!chosen.length) {
        list.textContent = "No questions match these filters.";
        return;
    }
    chosen.forEach((item, number) => {
        const card = document.createElement("div");
        card.className = "question-card";
        const text = document.createElement("div");
        text.className = "text";
        const tags = document.createElement("div");
        tags.innerHTML = `<span class="tag">${item.topic_name}</span><span class="tag ${item.level}">${item.level}</span>`;
        const body = document.createElement("div");
        body.textContent = `Q${number + 1}. ${item.text}`;
        text.append(tags, body);
        const button = document.createElement("button");
        button.className = "primary";
        button.textContent = "Solve";
        button.onclick = () => startSession({ bank_id: item.id }, null, "practice");
        card.append(text, button);
        list.appendChild(card);
    });
}

function startRandom(topic) {
    startSession({ solver_type: "application", topic }, null, "practice");
}

/* ================================================== 5. Solving session */

// Ask the backend to build the steps, then open the solving screen.
async function startSession(body, panelId, fromView) {
    if (busy) return;
    busy = true;
    try {
        const data = await postJSON(API.start, body);
        returnView = fromView;
        openSolver(data);
    } catch (error) {
        if (panelId) notify(panelId, error.message, true);
        else alert(error.message);
    } finally {
        busy = false;
    }
}

function openSolver(data) {
    currentSession = data.session_id;
    totalSteps = data.total_steps;
    stepResults = new Array(totalSteps);
    byId("solveQuestion").textContent = "Question: " + data.question;
    hide("finalResult");
    show("stepArea");
    buildTracker();
    showView("solve");
    showStep(data);
}

function leaveSolver() {
    currentSession = null;
    if (returnView === "upload") backToInput();
    showView(returnView);
}

// Row of numbered circles: current / correct / hint used / missed
function buildTracker() {
    const tracker = byId("tracker");
    tracker.innerHTML = "";
    for (let i = 0; i < totalSteps; i++) {
        const dot = document.createElement("div");
        dot.className = "dot";
        dot.id = "dot" + i;
        dot.textContent = i + 1;
        tracker.appendChild(dot);
    }
}

function refreshTracker() {
    for (let i = 0; i < totalSteps; i++) {
        byId("dot" + i).className =
            "dot " + (stepResults[i] || (i === currentStep ? "current" : ""));
    }
}

// Copy the server's numbers to the screen
function updateStatus(data) {
    byId("score").textContent = data.score;
    byId("maxScore").textContent = data.max_score;
    byId("correctCount").textContent = data.correct_count;
    byId("hintCount").textContent = data.hints_used;
    byId("progressBar").style.width = data.progress + "%";
    currentStep = data.current_step;
    refreshTracker();
}

// Show one step: its question, "how to type" line and either a text box or buttons
function showStep(data) {
    const step = data.step;
    stepCompleted = false;
    hintedThisStep = false;
    updateStatus(data);
    byId("stepTitle").textContent = `Step ${currentStep + 1} of ${totalSteps}: ${step.title}`;
    byId("stepQuestion").textContent = step.question;
    byId("formatLine").textContent = "✍️ How to type your answer: " + step.format;

    const useButtons = step.options.length > 0;
    byId("typedArea").classList.toggle("hidden", useButtons);
    byId("optionsArea").classList.toggle("hidden", !useButtons);
    byId("optionsArea").innerHTML = "";
    step.options.forEach((option) => {
        const button = document.createElement("button");
        button.textContent = option.label;
        button.onclick = () => submitAnswer(option.value);
        byId("optionsArea").appendChild(button);
    });

    byId("stepAnswer").value = "";
    byId("stepAnswer").disabled = false;
    byId("submitButton").disabled = false;
    const hintButton = byId("hintButton");
    hintButton.disabled = !step.verifiable;
    hintButton.textContent = step.verifiable ? "💡 Show hint (costs 1 mark)" : "No hint needed (no marks here)";
    hide("stepFeedback");
    hide("hintDisplay");
    hide("nextArea");
}

function showFeedback(message, good) {
    const box = byId("stepFeedback");
    box.className = "feedback " + (good ? "correct" : "incorrect");
    box.textContent = message;
}

// Lock the answer controls once the step is over
function lockStep() {
    stepCompleted = true;
    byId("stepAnswer").disabled = true;
    byId("submitButton").disabled = true;
    byId("optionsArea").querySelectorAll("button").forEach((b) => (b.disabled = true));
    byId("nextButton").textContent =
        currentStep + 1 >= totalSteps ? "Finish and see my score ➜" : "Continue to next step ➜";
    show("nextArea");
}

// Shared wrapper for the step buttons: sends session + step number + extras
async function stepRequest(url, extra, onSuccess) {
    if (!currentSession || busy) return;
    busy = true;
    const session = currentSession;
    try {
        const data = await postJSON(url, { session_id: session, step_index: currentStep, ...extra });
        if (session === currentSession) onSuccess(data);
    } catch (error) {
        showFeedback(error.message, false);
        show("stepFeedback");
    } finally {
        busy = false;
    }
}

function submitTyped() {
    const answer = byId("stepAnswer").value.trim();
    if (!answer) {
        showFeedback("Please type an answer first.", false);
        show("stepFeedback");
        return;
    }
    submitAnswer(answer);
}

function submitAnswer(answer) {
    if (stepCompleted) return;
    stepRequest(API.check, { answer }, (data) => {
        let text = data.message;
        if (!data.correct && data.hint_available) text += " Stuck? Use the hint (costs 1 mark).";
        if (data.explanation) text += " Explanation: " + data.explanation;
        showFeedback(text, data.correct);
        show("stepFeedback");
        if (data.can_continue) {
            if (!data.verified) stepResults[currentStep] = "unverified";
            else if (data.correct) stepResults[currentStep] = hintedThisStep ? "hint" : "full";
            else stepResults[currentStep] = "missed";
            lockStep();
        }
        updateStatus(data);
    });
}

function getHint() {
    if (!currentSession) return;
    // Warn before spending the mark (only while the step is still open)
    if (!stepCompleted && !hintedThisStep &&
        !confirm("Using the hint costs 1 mark - this step will then score 0. Show the hint?")) {
        return;
    }
    stepRequest(API.hint, {}, (data) => {
        if (!stepCompleted) hintedThisStep = true;
        updateStatus(data);
        byId("hintDisplay").textContent = "Hint: " + data.hint;
        show("hintDisplay");
    });
}

function nextStep() {
    stepRequest(API.next, {}, (data) => {
        if (!data.finished) {
            showStep(data);
            return;
        }
        updateStatus(data);
        showSummary(data);
        currentSession = null;
    });
}

// Final screen: score and a row for every step
function showSummary(data) {
    hide("stepArea");
    const labels = {
        full: "✅ Correct (1 mark)",
        hint: "💡 Correct with hint (0 marks)",
        missed: "❌ Not solved (0 marks)",
        unverified: "➖ Not checked (no marks)"
    };
    const rows = data.summary.map((item, i) =>
        `<tr><td>${i + 1}</td><td></td><td>${labels[item.result] || ""}</td></tr>`).join("");
    const box = byId("finalResult");
    box.innerHTML =
        `<h2 style="text-align:left;">Well done! 🎉</h2>
         <p style="font-size:20px; margin:8px 0;"></p>
         <table class="summary"><tr><th>#</th><th>Step</th><th>Result</th></tr>${rows}</table>
         <button class="primary" id="againPractice">More practice questions</button>
         <button class="secondary" id="againUpload">Upload another question</button>`;
    box.querySelector("p").textContent = data.message;
    // fill the step titles with textContent (safe against odd characters)
    box.querySelectorAll("tr").forEach((row, i) => {
        if (i > 0) row.children[1].textContent = data.summary[i - 1].title;
    });
    byId("againPractice").onclick = () => showView("practice");
    byId("againUpload").onclick = () => { backToInput(); showView("upload"); };
    show("finalResult");
}

// Start on the home screen
setKind("equation");
showView("home");
