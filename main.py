import streamlit as st
import time
import os
from datetime import datetime
from dotenv import load_dotenv
from utils import load_transcript, format_transcript_display, generate_summary, post_to_slack
from jira_client import AdobeJiraClient, MOCK_JIRA_DATA
import database as db

# Load environment variables
load_dotenv()
GLOBAL_SLACK_WEBHOOK = os.getenv("SLACK_WEBHOOK_URL") 
JIRA_PAT = os.getenv("JIRA_PAT")
OPENAI_KEY = os.getenv("OPENAI_API_KEY")

# Initialize DB
db.init_db()

# Page config
st.set_page_config(
    page_title="SprintSync",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- ADOBE SPECTRUM INSPIRED THEME ---
st.markdown("""
    <style>
    /* Font */
    @import url('https://fonts.googleapis.com/css2?family=Source+Sans+Pro:wght@400;600;700&display=swap');
    
    html, body, [class*="css"]  {
        font-family: 'Source Sans Pro', sans-serif;
        color: #2D333A;
    }
    
    /* Headers */
    .spectrum-Heading1 {
        font-size: 28px;
        font-weight: 700;
        color: #2D333A;
        margin-bottom: 8px;
    }
    .spectrum-Heading2 {
        font-size: 20px;
        font-weight: 600;
        color: #464E56;
        margin-bottom: 16px;
    }
    .spectrum-Body {
        font-size: 16px;
        color: #6E6E6E;
    }
    
    /* Cards */
    .spectrum-Card {
        background-color: white;
        border: 1px solid #E1E1E1;
        border-radius: 4px;
        padding: 24px;
        margin-bottom: 24px;
        box-shadow: 0 1px 4px rgba(0,0,0,0.05);
    }
    
    /* Buttons */
    .stButton button {
        background-color: #0265DC; /* Adobe Blue */
        color: white;
        border-radius: 16px;
        font-weight: 600;
        border: none;
        padding: 0.5rem 1rem;
    }
    .stButton button:hover {
        background-color: #0054B6;
    }
    
    /* Metric Cards */
    .metric-container {
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        padding: 16px;
        background: #FAFAFA;
        border-radius: 8px;
        border: 1px solid #EEE;
    }
    .metric-value {
        font-size: 24px;
        font-weight: 700;
        color: #0265DC;
    }
    .metric-label {
        font-size: 14px;
        color: #6E6E6E;
    }
    </style>
    """, unsafe_allow_html=True)

# --- SIDEBAR NAV ---
with st.sidebar:
    st.image("https://upload.wikimedia.org/wikipedia/commons/thumb/8/8d/Adobe_Corporate_Logo.png/1200px-Adobe_Corporate_Logo.png", width=100)
    st.markdown("<div style='margin-top: 10px; font-weight: 700; font-size: 18px;'>SprintSync</div>", unsafe_allow_html=True)
    st.caption("Team Alignment Platform")
    
    st.divider()
    
    # Team Selector
    all_teams = db.get_all_teams()
    team_names = [t['name'] for t in all_teams]
    if 'active_team_index' not in st.session_state:
        st.session_state['active_team_index'] = 0
    selected_team_name = st.selectbox("Workspace", team_names, index=st.session_state['active_team_index'])
    
    # Context Loading
    active_team = next((t for t in all_teams if t['name'] == selected_team_name), all_teams[0])
    active_team_id = active_team['id']
    team_config = db.get_team_config(active_team_id)
    current_jira_project = team_config['jira_project_key']
    current_webhook = team_config['slack_webhook'] or GLOBAL_SLACK_WEBHOOK
    
    st.divider()
    
    menu = st.radio(
        "Navigation",
        ["Home", "Standups", "My Impact", "Settings"],
        label_visibility="collapsed"
    )

# --- PAGE 1: HOME (JIRA) ---
if menu == "Home":
    st.markdown(f'<div class="spectrum-Heading1">Morning Briefing</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="spectrum-Body">Daily digest for <b>{selected_team_name}</b> (Project: {current_jira_project})</div>', unsafe_allow_html=True)
    st.write("") # Spacer

    # Controls
    col_act1, col_act2 = st.columns([1, 4])
    with col_act1:
        if st.button("Sync Updates", use_container_width=True):
            project_key = current_jira_project
            with st.spinner(f"Connecting to Jira ({project_key})..."):
                if JIRA_PAT:
                    client = AdobeJiraClient(JIRA_PAT)
                    # Fetching last 14 days (Sprint View)
                    tickets = client.get_recent_updates(project_key, hours_back=336)
                    if tickets:
                        st.session_state['jira_updates'] = tickets
                        st.success(f"Synced {len(tickets)} tickets")
                    else:
                        st.warning("No updates found.")
                        st.session_state['jira_updates'] = MOCK_JIRA_DATA
                else:
                    time.sleep(1)
                    st.session_state['jira_updates'] = MOCK_JIRA_DATA
    
    # Dashboard
    if 'jira_updates' in st.session_state:
        tickets = st.session_state['jira_updates']
        
        # --- FILTERS ROW ---
        col_search, col_person = st.columns([2, 1])
        
        with col_search:
            search_query = st.text_input("🔍 Search tickets...", placeholder="Filter by summary or key...").lower()
            
        with col_person:
            # Extract unique assignees
            all_assignees = sorted(list(set(t.get('assignee', 'Unassigned') for t in tickets)))
            selected_assignees = st.multiselect("Filter by Person", all_assignees, placeholder="All Assignees")

        # Apply Search & Person Filter FIRST
        if search_query:
            tickets = [t for t in tickets if search_query in t['summary'].lower() or search_query in t['key'].lower()]
            
        if selected_assignees:
            tickets = [t for t in tickets if t.get('assignee') in selected_assignees]
        
        # Analyze (on filtered set or full set? Usually metrics should reflect current view)
        # Let's keep metrics on the FILTERED set so the numbers match what you see.
        
        blocker_count = 0
        stale_count = 0
        review_count = 0
        unassigned_count = 0
        fresh_count = 0
        processed_tickets = []
        
        for t in tickets:
            status_lower = t['status'].lower()
            priority_lower = t['priority'].lower()
            assignee = t.get('assignee', 'Unassigned')
            comment_lower = t.get('latest_update', '').lower()
            
            # Logic: Blockers
            is_blocked = (any(x in status_lower for x in ['block', 'hold', 'stuck']) or 
                          any(x in priority_lower for x in ['highest', 'critical', 'p0', 'urgent']))
            
            # Logic: Needs Review
            is_review = 'review' in status_lower or any(x in comment_lower for x in ['pr ', 'pull request', 'review'])
            
            # Logic: Unassigned
            is_unassigned = assignee == "Unassigned" and status_lower not in ['done', 'closed']
            
            # Time Logic
            try:
                updated_str = t.get('updated', '')[:10] 
                updated_date = datetime.strptime(updated_str, "%Y-%m-%d")
                
                days_diff = (datetime.now() - updated_date).days
                
                # Format Display
                if days_diff == 0:
                    t['modified_display'] = "Today"
                    fresh_count += 1
                elif days_diff == 1:
                    t['modified_display'] = "Yesterday"
                    fresh_count += 1
                else:
                    t['modified_display'] = updated_date.strftime("%b %d")

                # Stale Logic (> 3 days)
                is_done = status_lower in ['done', 'resolved', 'closed', 'cancelled']
                if days_diff > 3 and not is_done:
                    stale_count += 1
                    t['status'] = f"[STALE] {t['status']}"
            except:
                t['modified_display'] = "-"
                pass

            # Apply Flags
            if is_blocked:
                blocker_count += 1
                t['priority'] = f"[CRITICAL] {t['priority']}"
            if is_review:
                review_count += 1
                t['status'] = f"[REVIEW] {t['status']}"
            if is_unassigned:
                unassigned_count += 1
                t['assignee'] = "Unassigned" # Just text
            
            processed_tickets.append(t)

        # Clean Metric Row
        m1, m2, m3, m4, m5 = st.columns(5)
        with m1:
            st.metric("Total Updates", len(tickets))
        with m2:
            st.metric("Last 24h", fresh_count)
        with m3:
            st.metric("Critical", blocker_count)
        with m4:
            st.metric("Needs Review", review_count)
        with m5:
            st.metric("Stale / Old", stale_count)
        
        st.write("")
        st.write("")

        # Clean Table
        st.markdown('<div class="spectrum-Heading2">Ticket Activity</div>', unsafe_allow_html=True)
        
        # --- ASSIGNEE FILTER ---
        all_assignees = sorted(list(set(t['assignee'] for t in tickets)))
        selected_assignee = st.selectbox("Filter by Assignee", ["All Members"] + all_assignees)
        
        filter_options = [
            "Show All", 
            f"Fresh ({fresh_count})",
            f"Critical ({blocker_count})", 
            f"Needs Review ({review_count})",
            f"Stale ({stale_count})",
            f"Unassigned ({unassigned_count})"
        ]
        
        filter_mode = st.radio("Smart Filter", filter_options, horizontal=True, label_visibility="collapsed")
        
        # apply assignee filter first
        if selected_assignee != "All Members":
            processed_tickets = [t for t in processed_tickets if t['assignee'] == selected_assignee]

        display_tickets = processed_tickets
        if "Critical" in filter_mode:
            display_tickets = [t for t in processed_tickets if "CRITICAL" in t['priority']]
        elif "Stale" in filter_mode:
            display_tickets = [t for t in processed_tickets if "STALE" in t['status']]
        elif "Review" in filter_mode:
            display_tickets = [t for t in processed_tickets if "REVIEW" in t['status'] or 'review' in t['status'].lower()]
        elif "Unassigned" in filter_mode:
            display_tickets = [t for t in processed_tickets if "Unassigned" in t['assignee']]
        elif "Fresh" in filter_mode:
             display_tickets = [t for t in processed_tickets if t['modified_display'] in ["Today", "Yesterday"]]

        st.dataframe(
            display_tickets,
            column_config={
                "key": st.column_config.Column("Key", width="small"),
                "summary": st.column_config.Column("Summary", width="medium"),
                "status": st.column_config.Column("Status"),
                "modified_display": st.column_config.Column("Last Modified"),
                "assignee": st.column_config.Column("Assignee"),
                "latest_update": st.column_config.Column("Latest Update", width="large"),
                "link": st.column_config.LinkColumn("Link"),
                "priority": st.column_config.Column("Priority"),
            },
            use_container_width=True,
            hide_index=True
        )
        
        st.divider()
        if st.button("Post Digest to Slack"):
            if current_webhook:
                lines = [f"• <{t['link']}|{t['key']}>: {t['status']} - {t['summary']}" for t in processed_tickets[:5]]
                msg = f"*Daily Jira Digest for {selected_team_name}*\n" + "\n".join(lines)
                post_to_slack(current_webhook, msg)
                db.log_activity(active_team_id, "Jira Digest", "Sent", msg)
                st.toast("Sent successfully", icon="✅")
            else:
                st.toast("Simulated: Sent to Slack", icon="✅")

# --- PAGE 2: STANDUPS ---
elif menu == "Standups":
    st.markdown(f'<div class="spectrum-Heading1">Standup Assistant</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="spectrum-Body">AI summaries from Microsoft Teams</div>', unsafe_allow_html=True)
    st.write("")

    tab1, tab2 = st.tabs(["Pending Reviews", "History"])

    with tab1:
        if 'summary_draft' in st.session_state and st.session_state['summary_draft']:
            with st.container():
                st.markdown('<div class="spectrum-Card">', unsafe_allow_html=True)
                st.info("Ready for Review: Daily Standup")
                
                col1, col2 = st.columns(2)
                with col1:
                    st.caption("Original Transcript")
                    with st.expander("View Source"):
                        data = load_transcript()
                        st.markdown(format_transcript_display(data))
                with col2:
                    st.caption("AI Generated Summary")
                    final_text = st.text_area("Edit", value=st.session_state['summary_draft'], height=300, label_visibility="collapsed")
                    
                    if st.button("Approve & Post"):
                        if current_webhook:
                            post_to_slack(current_webhook, final_text)
                        db.log_activity(active_team_id, "Standup Summary", "Sent", final_text)
                        st.session_state['summary_draft'] = None
                        st.toast("Published to Slack")
                        time.sleep(1)
                        st.rerun()
                st.markdown('</div>', unsafe_allow_html=True)
        else:
            st.info("No pending summaries.")

    with tab2:
        history = db.get_recent_activity(active_team_id)
        if history:
            st.dataframe(history, use_container_width=True)
        else:
            st.write("No history found.")

# --- PAGE 3: MY IMPACT (PERFORMANCE) ---
elif menu == "My Impact":
    st.markdown(f'<div class="spectrum-Heading1">My Impact</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="spectrum-Body">Performance review helper for <b>{selected_team_name}</b></div>', unsafe_allow_html=True)
    st.write("")

    with st.container():
        st.markdown('<div class="spectrum-Card">', unsafe_allow_html=True)
        col_i1, col_i2, col_i3 = st.columns([2, 1, 1])
        with col_i1:
            target_user = st.text_input("Enter Adobe ID / Name", placeholder="e.g. bka")
        with col_i2:
            time_range = st.selectbox("Timeframe", ["Last 3 Months", "Last 6 Months", "Last Year"])
        with col_i3:
            st.write("")
            st.write("") # Alignment
            if st.button("Generate Report", use_container_width=True):
                if target_user:
                    days = 90
                    if "6 Months" in time_range: days = 180
                    if "Year" in time_range: days = 365
                    
                    with st.spinner("Analyzing Jira History..."):
                        if JIRA_PAT:
                            client = AdobeJiraClient(JIRA_PAT)
                            impact_data = client.get_user_impact(current_jira_project, target_user, days)
                            st.session_state['impact_data'] = impact_data
                            st.session_state['impact_user'] = target_user
                        else:
                            time.sleep(1)
                            st.session_state['impact_data'] = MOCK_JIRA_DATA
                            st.session_state['impact_user'] = "Mock User"
        st.markdown('</div>', unsafe_allow_html=True)

    if 'impact_data' in st.session_state and st.session_state.get('impact_data'):
        data = st.session_state['impact_data']
        user = st.session_state['impact_user']
        
        # Calculate Stats
        total = len(data)
        completed = len([t for t in data if t['status'] in ['Done', 'Resolved', 'Closed']])
        critical_fixes = len([t for t in data if 'High' in t['priority'] or 'Critical' in t['priority']])
        
        st.markdown(f"### Impact Report: {user}")
        
        m1, m2, m3 = st.columns(3)
        with m1:
            st.metric("Tickets Touched", total)
        with m2:
            st.metric("Completed Features", completed)
        with m3:
            st.metric("Critical Fixes", critical_fixes)
            
        st.write("")
        st.markdown("#### Key Contributions")
        st.dataframe(
            data,
            column_config={
                "key": "ID",
                "summary": "Summary",
                "status": "Final Status",
                "priority": "Priority"
            },
            use_container_width=True
        )
    elif 'impact_data' in st.session_state:
        st.warning("No data found for this user in this timeframe.")


# --- PAGE 4: SETTINGS ---
elif menu == "Settings":
    st.markdown(f'<div class="spectrum-Heading1">Settings</div>', unsafe_allow_html=True)
    
    with st.container():
        st.markdown("### Jira Integration")
        col1, col2 = st.columns(2)
        with col1:
            new_proj = st.text_input("Project Key", value=current_jira_project)
            if st.button("Save"):
                db.update_team_config(active_team_id, jira_key=new_proj)
                st.success("Saved")
                time.sleep(0.5)
                st.rerun()
        with col2:
            st.text_input("Instance", value="jira.corp.adobe.com", disabled=True)
    
    st.divider()
    
    with st.expander("Advanced / Developer Mode"):
        if st.button("Simulate Incoming Meeting Webhook"):
            t_data = load_transcript()
            t_text = format_transcript_display(t_data)
            draft = generate_summary(t_text, OPENAI_KEY)
            st.session_state['summary_draft'] = draft
            st.success("Draft created in Standups tab")
