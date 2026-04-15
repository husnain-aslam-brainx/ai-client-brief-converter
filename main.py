from flask import Flask, request, render_template, redirect, url_for
from docx import Document
import io
import os
import uuid
import logging
import google.generativeai as genai
import json

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# In-memory storage
brief_store = {}

# Configure Gemini API
# Ensure GEMINI_API_KEY is set as an environment variable
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
if not GEMINI_API_KEY:
    logger.error("GEMINI_API_KEY environment variable not set.")
    # Exit or handle this error appropriately in a production environment
else:
    genai.configure(api_key=GEMINI_API_KEY)
    model = genai.GenerativeModel('gemini-1.5-pro') # Using gemini-1.5-pro as a powerful model

def analyze_brief_for_ambiguities(brief_text, past_clarifications=None):
    if not GEMINI_API_KEY:
        return [{"question": "AI model not configured due to missing API key.", "id": str(uuid.uuid4())}]

    clarification_context = ""
    if past_clarifications:
        for cl_id, cl_text in past_clarifications.items():
            clarification_context += f"\nPrevious Clarification (ID: {cl_id}): {cl_text}"

    prompt = f"""You are an AI assistant designed to identify ambiguities in client briefs. 
    Analyze the following client brief and identify any statements, requirements, or areas that are vague, 
    unclear, or could lead to multiple interpretations by a development team. 
    For each ambiguity, provide a concise question that a human user can answer to clarify it. 
    Respond with a JSON array of objects, where each object has a 'question' field for the clarifying question. 
    If no ambiguities are found, respond with an empty JSON array [].

    {clarification_context}

    Client Brief:
    '''
    {brief_text}
    '''
    """
    try:
        response = model.generate_content(prompt)
        # Robustly handle cases where the model might return non-JSON or empty string
        try:
            ambiguities = json.loads(response.text.strip())
        except json.JSONDecodeError:
            logger.warning(f"AI model did not return valid JSON for ambiguities: {response.text}")
            return [] # Return empty list if JSON is invalid

        # Add unique IDs to each ambiguity for tracking and initialize clarification field
        for ambiguity in ambiguities:
            ambiguity['id'] = str(uuid.uuid4())
            ambiguity['clarification'] = ''
        return ambiguities
    except Exception as e:
        logger.error(f"Error analyzing brief for ambiguities: {e}")
        return [{"question": f"Failed to analyze brief for ambiguities: {e}", "id": str(uuid.uuid4())}]

def generate_dev_tasks(resolved_brief_content):
    if not GEMINI_API_KEY:
        return [{"title": "AI model not configured", "description": "Cannot generate tasks without API key."}]

    prompt = f"""You are an AI assistant that converts a fully clarified client brief into dev-ready tasks. 
    Based on the following resolved client brief, generate a list of actionable development tasks. 
    Each task should have a clear title, a detailed description, and a suggested category (e.g., 'Frontend', 'Backend', 'Database', 'API', 'UI/UX').
    Respond with a JSON array of objects, where each object has 'title', 'description', and 'category' fields.
    Example:
    [{{"title": "Implement user authentication API endpoint", "description": "Create a /login and /register endpoint with JWT authentication.", "category": "Backend"}}]

    Resolved Client Brief:
    '''
    {resolved_brief_content}
    '''
    """
    try:
        response = model.generate_content(prompt)
        try:
            tasks = json.loads(response.text.strip())
        except json.JSONDecodeError:
            logger.warning(f"AI model did not return valid JSON for tasks: {response.text}")
            return []
        return tasks
    except Exception as e:
        logger.error(f"Error generating dev tasks: {e}")
        return [{"title": f"Failed to generate tasks: {e}", "description": "", "category": ""}]

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/upload-docx", methods=["POST"])
def upload_docx():
    if 'file' not in request.files:
        return "No file part"
    file = request.files['file']
    if file.filename == '':
        return "No selected file"
    if file and file.filename.endswith('.docx'):
        document = Document(io.BytesIO(file.read()))
        full_text = []
        for paragraph in document.paragraphs:
            full_text.append(paragraph.text)
        extracted_content = "\n".join(full_text)

        brief_id = str(uuid.uuid4())
        ambiguities = analyze_brief_for_ambiguities(extracted_content)

        brief_store[brief_id] = {
            "filename": file.filename,
            "original_content": extracted_content,
            "extracted_text": extracted_content,
            "ambiguities": ambiguities,
            "tasks": []
        }
        return redirect(url_for('show_brief', brief_id=brief_id))
    else:
        return "Invalid file format. Please upload a .docx file."

@app.route("/brief/<brief_id>")
def show_brief(brief_id):
    brief = brief_store.get(brief_id)
    if not brief:
        return "Brief not found", 404
    # Check if all ambiguities are resolved
    all_resolved = all(amb['clarification'] for amb in brief['ambiguities'])
    return render_template("brief.html", brief=brief, all_resolved=all_resolved)

@app.route("/submit-clarifications/<brief_id>", methods=["POST"])
def submit_clarifications(brief_id):
    brief = brief_store.get(brief_id)
    if not brief:
        return "Brief not found", 404

    past_clarifications = {}
    for ambiguity in brief['ambiguities']:
        form_field_name = f"clarification_{ambiguity['id']}"
        if form_field_name in request.form:
            clarification_text = request.form[form_field_name].strip()
            ambiguity['clarification'] = clarification_text
            if clarification_text: # Only add non-empty clarifications to context
                past_clarifications[ambiguity['id']] = clarification_text
    
    # Re-analyze with new clarifications
    # Concatenate original brief with all clarifications to send to AI for re-evaluation
    resolved_content_parts = [brief['original_content']]
    for amb in brief['ambiguities']:
        if amb['clarification']:
            resolved_content_parts.append(f"Clarification for \'{amb['question']}\': {amb['clarification']}")
    
    combined_content = "\n\n---\n\n".join(resolved_content_parts)
    
    new_ambiguities = analyze_brief_for_ambiguities(combined_content, past_clarifications)

    if not new_ambiguities:
        # All ambiguities resolved, generate tasks
        brief['tasks'] = generate_dev_tasks(combined_content)
    brief['ambiguities'] = new_ambiguities # Update with new ambiguities (or empty list if resolved)
    
    return redirect(url_for('show_brief', brief_id=brief_id))

@app.route("/tasks/<brief_id>")
def show_tasks(brief_id):
    brief = brief_store.get(brief_id)
    if not brief:
        return "Brief not found", 404
    return render_template("tasks.html", brief=brief)

if __name__ == '__main__':
    app.run(debug=True, port=8000)
