import streamlit as st
import auth_ui
import dashboard_ui
import recruiter_ui

st.set_page_config(page_title="Job Matcher Pro", page_icon="💼", layout="wide")

def main():
    if 'logged_in' not in st.session_state:
        st.session_state['logged_in'] = False
    
    if 'role' not in st.session_state:
        st.session_state['role'] = None

    if not st.session_state['logged_in']:
        # User is NOT logged in.
        auth_ui.main() 
    else:
        # User IS logged in. Check their role.
        if st.session_state['role'] == "Recruiter":
            recruiter_ui.main()
        else:
            dashboard_ui.main()

if __name__ == '__main__':
    main()