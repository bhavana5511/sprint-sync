import requests
import os
from typing import List, Dict, Optional
from datetime import datetime

class AdobeJiraClient:
    def __init__(self, pat_token: str):
        # Using the standard internal URL from the Wiki
        self.base_url = "https://jira.corp.adobe.com"
        self.headers = {
            "Authorization": f"Bearer {pat_token}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

    def get_recent_updates(self, project_key: str, hours_back: int = 24) -> List[Dict]:
        """
        Fetches tickets updated in the last N hours for a specific project.
        """
        jql = f"project = {project_key} AND updated >= -{hours_back}h ORDER BY updated DESC"
        
        params = {
            "jql": jql,
            "maxResults": 100,
            "fields": "summary,status,assignee,updated,priority,comment,created"
        }

        try:
            response = requests.get(
                f"{self.base_url}/rest/api/2/search",
                headers=self.headers,
                params=params,
                timeout=10
            )
            
            if response.status_code == 200:
                issues = response.json().get('issues', [])
                return self._format_issues(issues)
            else:
                print(f"Jira API Error: {response.status_code} - {response.text}")
                return []
                
        except Exception as e:
            print(f"Connection Error: {str(e)}")
            return []

    def get_user_impact(self, project_key: str, username: str, days_back: int = 90) -> List[Dict]:
        """
        Fetch tickets where the user was the assignee in the last N days.
        Used for performance reviews.
        """
        # Note: 'assignee was' searches history. 'assignee =' searches current.
        # For simplicity and speed in demo, we check current or past assignment.
        jql = f"project = {project_key} AND assignee was '{username}' AND updated >= -{days_back}d ORDER BY updated DESC"
        
        params = {
            "jql": jql,
            "maxResults": 50, # Limit for performance
            "fields": "summary,status,priority,created,updated,resolutiondate"
        }
        
        try:
            response = requests.get(
                f"{self.base_url}/rest/api/2/search",
                headers=self.headers,
                params=params,
                timeout=15
            )
            
            if response.status_code == 200:
                issues = response.json().get('issues', [])
                return self._format_issues(issues)
            return []
        except:
            return []

    def get_user_impact(self, project_key: str, username: str, days_back: int) -> List[Dict]:
        """
        Fetch deep history for a specific user (Assignee, Was Assignee, Reporter).
        """
        # Note: 'assignee was' is powerful but can be slow. 
        # For speed, we will stick to 'assignee = user' OR 'reporter = user' 
        # If username is an email (Adobe ID), JQL handles it.
        
        jql = f"project = {project_key} AND (assignee = '{username}' OR reporter = '{username}') AND updated >= -{days_back}d ORDER BY updated DESC"
        
        params = {
            "jql": jql,
            "maxResults": 100, # Cap at 100 for performance in demo
            "fields": "summary,status,assignee,updated,priority,created"
        }
        
        try:
            response = requests.get(
                f"{self.base_url}/rest/api/2/search",
                headers=self.headers,
                params=params,
                timeout=15
            )
            if response.status_code == 200:
                issues = response.json().get('issues', [])
                return self._format_issues(issues)
            return []
        except:
            return []

    def _format_issues(self, issues: List) -> List[Dict]:
        """Parse the raw Jira JSON into a clean format."""
        formatted = []
        for issue in issues:
            fields = issue.get('fields', {})
            assignee = fields.get('assignee', {})
            
            # Extract last comment if exists
            comments = fields.get('comment', {}).get('comments', [])
            last_comment = "No recent comments"
            if comments:
                # Get the last comment body and truncate it
                raw_body = comments[-1].get('body', '')
                last_comment = (raw_body[:75] + '...') if len(raw_body) > 75 else raw_body
                author = comments[-1].get('author', {}).get('displayName', 'Unknown')
                last_comment = f"{last_comment} (-{author})"
            
            formatted.append({
                "key": issue.get('key'),
                "summary": fields.get('summary'),
                "status": fields.get('status', {}).get('name'),
                "updated": fields.get('updated'),  # Keep raw date for logic
                "created": fields.get('created'),
                "assignee": assignee.get('displayName') if assignee else "Unassigned",
                "priority": fields.get('priority', {}).get('name'),
                "latest_update": last_comment,
                "link": f"{self.base_url}/browse/{issue.get('key')}"
            })
        return formatted

# Mock Data for Fallback
MOCK_JIRA_DATA = [
    {"key": "GAR-101", "summary": "Implement OpenAI Integration", "status": "In Progress", "assignee": "Bhavana", "priority": "High"},
    {"key": "GAR-102", "summary": "Design Dashboard UI", "status": "Done", "assignee": "Sarah", "priority": "Medium"},
    {"key": "GAR-103", "summary": "Fix Teams Webhook Bug", "status": "To Do", "assignee": "John", "priority": "Highest"},
]

