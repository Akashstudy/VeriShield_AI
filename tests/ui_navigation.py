"""Drive the real workbench navigation in Streamlit UI tests."""


def open_view(app, view):
    page = "Security Tests" if view in ("Run a test", "Results") else view
    app.sidebar.radio[0].set_value(page).run()
    if page == "Security Tests":
        app.radio(key="test_view").set_value(view).run()
