import streamlit as st

from database.db import (
    create_emergency,
    create_sos_alert,
    get_emergencies,
    get_resources,
    get_dashboard_stats
)

from backend.priority import calculate_priority
from backend.llm import analyze_emergency
from backend.allocation import allocate_resources


def show_metrics():

    stats = get_dashboard_stats()

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Active Emergencies", stats["total"])
    col2.metric("Critical Emergencies", stats["critical"])
    col3.metric("Available Resources", stats["available"])
    col4.metric("Active SOS Alerts", stats["sos"])


def emergency_form():

    st.subheader("Report New Emergency")

    emergency_types = [
        "Flood",
        "Fire",
        "Road Accident",
        "Earthquake",
        "Medical Emergency",
        "Building Collapse",
        "Cyclone",
        "Industrial Accident",
        "Chemical Leak",
        "Landslide",
        "Other"
    ]

    with st.form("emergency_form"):

        emergency_type = st.selectbox(
            "Emergency Type",
            emergency_types
        )

        location = st.text_input(
            "Emergency Location",
            value="Tambaram"
        )

        col1, col2 = st.columns(2)

        with col1:
            latitude = st.number_input(
                "Latitude",
                value=12.9249,
                format="%.6f"
            )

        with col2:
            longitude = st.number_input(
                "Longitude",
                value=80.1000,
                format="%.6f"
            )

        victim_count = st.number_input(
            "Number of Victims",
            min_value=0,
            max_value=10000,
            value=1
        )

        severity = st.slider(
            "Severity",
            1, 5, 3
        )

        medical_risk = st.slider(
            "Medical Risk",
            1, 5, 3
        )

        urgency = st.slider(
            "Urgency",
            1, 5, 3
        )

        vulnerability = st.slider(
            "Vulnerability",
            0, 5, 0
        )

        waiting_time = st.number_input(
            "Waiting Time (Minutes)",
            min_value=0,
            max_value=10000,
            value=0
        )

        description = st.text_area(
            "Emergency Description",
            placeholder="Describe the emergency situation..."
        )

        submitted = st.form_submit_button(
            "🚨 Submit Emergency",
            use_container_width=True
        )

    if submitted:

        if not location.strip() or not description.strip():

            st.error("Please enter location and description.")

            return

        with st.spinner("Analyzing emergency and allocating resources..."):

            # STEP 1: Priority Scoring

            score, classification = calculate_priority(
                severity=severity,
                victim_count=victim_count,
                urgency=urgency,
                vulnerability=vulnerability,
                waiting_time=waiting_time,
                medical_risk=medical_risk
            )

            # STEP 2: LLM Analysis

            analysis = analyze_emergency(
                emergency_type,
                description,
                victim_count,
                severity
            )

            # STEP 3: Save Emergency

            emergency_data = {
                "emergency_type": emergency_type,
                "location": location,
                "latitude": latitude,
                "longitude": longitude,
                "victim_count": victim_count,
                "severity": severity,
                "medical_risk": medical_risk,
                "urgency": urgency,
                "vulnerability": vulnerability,
                "waiting_time": waiting_time,
                "description": description,
                "priority_score": score,
                "classification": classification,
                "llm_analysis": analysis["summary"]
            }

            emergency_id = create_emergency(emergency_data)

            emergency_data["id"] = emergency_id

            # STEP 4: Generate SOS Alert

            create_sos_alert(
                emergency_id,
                analysis["summary"],
                classification
            )

            # STEP 5: Hungarian Algorithm Allocation

            allocation = allocate_resources(
                emergency_data,
                analysis["required_resources"]
            )

        st.session_state["last_emergency"] = {
            "id": emergency_id,
            "score": score,
            "classification": classification,
            "analysis": analysis,
            "allocation": allocation
        }

        st.rerun()


def show_emergency_result():

    result = st.session_state.get("last_emergency")

    if not result:
        return

    st.divider()

    st.subheader("Emergency Analysis Result")

    st.write(f"Emergency ID: {result['id']}")

    st.metric(
        "Priority Score",
        f"{result['score']}/100"
    )

    st.write(
        f"Classification: **{result['classification']}**"
    )

    st.write("### LLM Analysis")

    st.info(result["analysis"]["summary"])

    st.write("### Required Resources")

    for resource in result["analysis"]["required_resources"]:
        st.write(f"• {resource}")

    st.write("### Safety Recommendations")

    for recommendation in result["analysis"]["safety_recommendations"]:
        st.write(f"• {recommendation}")

    st.write("### Resource Allocation")

    allocation = result["allocation"]

    if allocation["success"]:

        st.success(allocation["message"])

        st.dataframe(
            allocation["assignments"],
            use_container_width=True
        )

    else:

        st.warning(allocation["message"])


def show_emergency_list():

    st.subheader("Emergency List")

    emergencies = get_emergencies()

    if emergencies:

        st.dataframe(
            emergencies,
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info("No emergencies reported yet.")


def show_resource_list():

    st.subheader("Available Resources")

    resources = get_resources()

    if resources:

        st.dataframe(
            resources,
            use_container_width=True,
            hide_index=True
        )

    else:

        st.warning("No resources found.")


def run_dashboard():

    st.set_page_config(
        page_title="AERAS - Adaptive Emergency Response",
        page_icon="🚨",
        layout="wide"
    )

    st.title("🚨 AERAS")

    st.subheader(
        "Adaptive Emergency Resource Allocation System"
    )

    st.caption(
        "LLM Analysis | Priority Scoring | SOS Alerts | "
        "Hungarian Algorithm | Dynamic Resource Allocation"
    )

    show_metrics()

    st.divider()

    menu = st.sidebar.radio(
        "Navigation",
        [
            "Dashboard",
            "Report Emergency",
            "Emergency List",
            "Resources"
        ]
    )

    if menu == "Dashboard":

        st.header("Emergency Response Dashboard")

        show_emergency_list()

        show_resource_list()

        show_emergency_result()

    elif menu == "Report Emergency":

        emergency_form()

        show_emergency_result()

    elif menu == "Emergency List":

        show_emergency_list()

    elif menu == "Resources":

        show_resource_list()