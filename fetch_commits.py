#!/usr/bin/env python3
"""
Fetch all commits for a user across a GitHub organization.
"""

import requests
import argparse
import json
import csv
import sys
from datetime import datetime
from time import sleep


def fetch_commits(org, username, token, start_date=None, end_date=None, verbose=False):
    """
    Fetch all commits for a user in an organization.

    Args:
        org: GitHub organization name
        username: GitHub username to search for
        token: GitHub API token
        start_date: Start date in YYYY-MM-DD format (optional)
        end_date: End date in YYYY-MM-DD format (optional)
        verbose: Print detailed progress information

    Returns:
        List of commit objects
    """
    base_url = "https://api.github.com/search/commits"

    # Build the search query
    query_parts = [f"org:{org}", f"author:{username}"]

    if start_date and end_date:
        query_parts.append(f"committer-date:{start_date}..{end_date}")
    elif start_date:
        query_parts.append(f"committer-date:>={start_date}")
    elif end_date:
        query_parts.append(f"committer-date:<={end_date}")

    query = "+".join(query_parts)

    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.cloak-preview+json",  # Required for commit search
    }

    all_commits = []
    page = 1
    per_page = 100  # Maximum allowed by GitHub API

    while True:
        # Build URL manually to avoid double-encoding issues with + in query
        url = f"{base_url}?q={query}&per_page={per_page}&page={page}&sort=committer-date&order=desc"

        if verbose:
            print(f"Fetching page {page}...", file=sys.stderr)
            print(f"URL: {url}", file=sys.stderr)

        try:
            response = requests.get(url, headers=headers)

            # Check rate limit
            remaining = int(response.headers.get('X-RateLimit-Remaining', 0))
            if verbose:
                print(f"Rate limit remaining: {remaining}", file=sys.stderr)

            if response.status_code == 403 and remaining == 0:
                reset_time = int(response.headers.get('X-RateLimit-Reset', 0))
                reset_datetime = datetime.fromtimestamp(reset_time)
                print(f"Rate limit exceeded. Resets at {reset_datetime}", file=sys.stderr)
                sys.exit(1)

            response.raise_for_status()

            data = response.json()
            items = data.get('items', [])

            if not items:
                break

            all_commits.extend(items)

            if verbose:
                print(f"  Found {len(items)} commits (total: {len(all_commits)})", file=sys.stderr)

            # GitHub search API returns max 1000 results
            if len(all_commits) >= data.get('total_count', 0) or page * per_page >= 1000:
                break

            page += 1

            # Be nice to the API
            sleep(0.5)

        except requests.exceptions.RequestException as e:
            print(f"Error fetching commits: {e}", file=sys.stderr)
            if hasattr(e, 'response') and e.response is not None:
                print(f"Response: {e.response.text}", file=sys.stderr)
            sys.exit(1)

    return all_commits


def format_commit(commit):
    """Format a commit object for display."""
    sha = commit['sha'][:7]
    message = commit['commit']['message'].split('\n')[0]  # First line only
    date = commit['commit']['committer']['date']
    repo = commit['repository']['full_name']
    url = commit['html_url']

    return {
        'sha': sha,
        'date': date,
        'repository': repo,
        'message': message,
        'url': url
    }


def main():
    parser = argparse.ArgumentParser(
        description='Fetch all commits for a user across a GitHub organization'
    )
    parser.add_argument('org', help='GitHub organization name')
    parser.add_argument('username', help='GitHub username')
    parser.add_argument('--token', required=True, help='GitHub API token')
    parser.add_argument('--start-date', help='Start date (YYYY-MM-DD)')
    parser.add_argument('--end-date', help='End date (YYYY-MM-DD)')
    parser.add_argument('--format', choices=['csv', 'json', 'simple', 'detailed'],
                        default='csv', help='Output format')
    parser.add_argument('--verbose', '-v', action='store_true',
                        help='Verbose output')

    args = parser.parse_args()

    # Fetch commits
    commits = fetch_commits(
        args.org,
        args.username,
        args.token,
        args.start_date,
        args.end_date,
        args.verbose
    )

    if args.verbose:
        print(f"\nTotal commits found: {len(commits)}\n", file=sys.stderr)

    # Output results
    if args.format == 'csv':
        writer = csv.writer(sys.stdout)
        # Write header
        writer.writerow(['Date', 'SHA', 'Repository', 'Author', 'Message', 'URL'])
        # Write data
        for commit in commits:
            formatted = format_commit(commit)
            writer.writerow([
                formatted['date'],
                formatted['sha'],
                formatted['repository'],
                commit['commit']['author']['name'],
                formatted['message'],
                formatted['url']
            ])
    elif args.format == 'json':
        print(json.dumps(commits, indent=2))
    elif args.format == 'detailed':
        for commit in commits:
            formatted = format_commit(commit)
            print(f"{formatted['date']} | {formatted['sha']} | {formatted['repository']}")
            print(f"  {formatted['message']}")
            print(f"  {formatted['url']}")
            print()
    else:  # simple
        for commit in commits:
            formatted = format_commit(commit)
            print(f"{formatted['date']} | {formatted['sha']} | {formatted['repository']} | {formatted['message']}")

    if len(commits) >= 1000:
        print("\nWarning: Hit GitHub's 1000 result limit. Consider narrowing your date range.",
              file=sys.stderr)


if __name__ == '__main__':
    main()
