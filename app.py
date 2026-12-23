import io
import csv
from datetime import date

import altair as alt
import pandas as pd
import streamlit as st
from supabase import create_client

st.set_page_config(page_title="Personal Expense Tracker", page_icon="💰", layout="wide")

MONTHS = ["January", "February", "March", "April", "May", "June",
          "July", "August", "September", "October", "November", "December"]
CATEGORIES = ["Food", "Travel", "Shopping", "College", "Other"]
PAYMENT_METHODS = ["Cash", "UPI", "Debit Card", "Credit Card", "Net Banking", "Wallet", "Other"]


def make_client():
    client = create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])
    if st.session_state.get("access_token") and st.session_state.get("refresh_token"):
        client.auth.set_session(st.session_state.access_token, st.session_state.refresh_token)
    return client


def save_session(session):
    st.session_state.access_token = session.access_token
    st.session_state.refresh_token = session.refresh_token
    st.session_state.user_id = session.user.id
    st.session_state.user_email = session.user.email


def logout():
    for key in ["access_token", "refresh_token", "user_id", "user_email",
                "expenses", "budgets", "savings_goal", "editing"]:
        st.session_state.pop(key, None)


def load_data(db, uid):
    ex = db.table("expenses").select("*").eq("user_id", uid).order("expense_date", desc=True).execute().data or []
    bu = db.table("budgets").select("*").eq("user_id", uid).execute().data or []
    sg = db.table("savings_goals").select("goal").eq("user_id", uid).maybe_single().execute().data
    expenses = [{
        "id": x["id"], "date": date.fromisoformat(x["expense_date"]),
        "amount": float(x["amount"]), "description": x["description"],
        "category": x.get("category") or "Other",
        "payment_method": x.get("payment_method") or "Other"
    } for x in ex]
    budgets = {f'{x["year"]}-{x["month"]}': float(x["amount"]) for x in bu}
    savings = float(sg["goal"]) if sg else 0.0
    return expenses, budgets, savings


def csv_text(rows):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(["date", "amount", "description", "category", "payment_method"])
    for x in rows:
        writer.writerow([x["date"].isoformat(), x["amount"], x["description"],
                         x["category"], x.get("payment_method", "Other")])
    return buf.getvalue()


st.title("💰 Personal Expense Tracker")
st.caption("Track, analyze, and manage your personal spending.")

try:
    db = make_client()
except Exception:
    st.error("Supabase configuration is missing or invalid.")
    st.info("Check .streamlit/secrets.toml for SUPABASE_URL and SUPABASE_KEY. On Streamlit Cloud, add these under App settings → Secrets.")
    st.stop()

# Authentication
if not st.session_state.get("access_token"):
    st.divider()
    st.subheader("🔐 Login or Create an Account")
    login, signup = st.tabs(["Login", "Create Account"])
    with login:
        with st.form("login_form"):
            email = st.text_input("Email address")
            password = st.text_input("Password", type="password")
            submit = st.form_submit_button("Login", type="primary")
        if submit:
            try:
                result = db.auth.sign_in_with_password({"email": email.strip(), "password": password})
                save_session(result.session)
                st.rerun()
            except Exception:
                st.error("Login failed. Check your email and password.")
    with signup:
        with st.form("signup_form"):
            new_email = st.text_input("Email address", key="new_email")
            new_password = st.text_input("Create password", type="password")
            confirm = st.text_input("Confirm password", type="password")
            create = st.form_submit_button("Create Account", type="primary")
        if create:
            if not new_email.strip() or not new_password:
                st.error("Enter an email address and password.")
            elif len(new_password) < 6:
                st.error("Password must contain at least 6 characters.")
            elif new_password != confirm:
                st.error("Passwords do not match.")
            else:
                try:
                    result = db.auth.sign_up({"email": new_email.strip(), "password": new_password})
                    if result.session:
                        save_session(result.session)
                        st.success("Account created!")
                        st.rerun()
                    else:
                        st.success("Account created. Check your email for the confirmation link, then log in.")
                except Exception:
                    st.error("Could not create account. This email may already be registered.")
    st.caption("Each account has its own private expenses, budgets, and savings goal.")
    st.stop()

# Load signed-in user's data
try:
    db = make_client()
    uid = st.session_state.user_id
    if "expenses" not in st.session_state:
        ex, bu, sg = load_data(db, uid)
        st.session_state.expenses, st.session_state.budgets, st.session_state.savings_goal = ex, bu, sg
    if "editing" not in st.session_state:
        st.session_state.editing = None
except Exception:
    logout()
    st.warning("Your login session expired. Please log in again.")
    st.rerun()

left, right = st.columns([5, 1])
left.caption(f"Signed in as {st.session_state.get('user_email', '')}")
if right.button("Log out"):
    try:
        db.auth.sign_out()
    except Exception:
        pass
    logout()
    st.rerun()

expenses = st.session_state.expenses
today = date.today()

# Dashboard
total = sum(x["amount"] for x in expenses)
this_month = sum(x["amount"] for x in expenses if x["date"].year == today.year and x["date"].month == today.month)
methods = {}
for x in expenses:
    methods[x["payment_method"]] = methods.get(x["payment_method"], 0) + 1
top_method = max(methods, key=methods.get) if methods else "None"
st.divider()
st.subheader("📊 Dashboard")
a, b, c, d = st.columns(4)
a.metric("💰 Total Spent", f"₹{total:,.2f}")
b.metric("📅 This Month", f"₹{this_month:,.2f}")
c.metric("🧾 Total Expenses", len(expenses))
d.metric("💳 Most Used Payment", top_method)

# Add expense
with st.expander("➕ Add New Expense", expanded=True):
    with st.form("add_expense", clear_on_submit=True):
        amount = st.number_input("💰 Amount (₹)", min_value=0.0, step=10.0, format="%.2f")
        description = st.text_input("📝 Description")
        category = st.selectbox("🏷️ Category", CATEGORIES)
        method = st.selectbox("💳 Payment Method", PAYMENT_METHODS)
        expense_date = st.date_input("📅 Date", value=today)
        add = st.form_submit_button("➕ Add Expense", type="primary")
    if add:
        if amount <= 0 or not description.strip():
            st.error("Enter an amount greater than zero and a description.")
        else:
            try:
                db.table("expenses").insert({
                    "user_id": uid, "expense_date": expense_date.isoformat(),
                    "amount": float(amount), "description": description.strip(),
                    "category": category, "payment_method": method
                }).execute()
                st.success("Expense added!")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not save expense: {exc}")

# Month/year selector
st.divider()
st.subheader("📅 Select Month")
years = list(range(min(2025, today.year - 4), max(2027, today.year + 2) + 1))
mcol, ycol = st.columns(2)
selected_month = mcol.selectbox("Choose a month", MONTHS, index=today.month - 1, key="selected_month")
selected_year = ycol.selectbox("Choose a year", years, index=years.index(today.year), key="selected_year")
month_num = MONTHS.index(selected_month) + 1
selected = [x for x in expenses if x["date"].year == selected_year and x["date"].month == month_num]
month_total = sum(x["amount"] for x in selected)

# Insights
st.divider()
st.subheader("💡 Spending Insights")
if selected:
    highest = max(selected, key=lambda x: x["amount"])
    avg = month_total / len(selected)
    cats = {}
    for x in selected:
        cats[x["category"]] = cats.get(x["category"], 0) + x["amount"]
    c1, c2, c3 = st.columns(3)
    c1.metric("💸 Highest Expense", f"₹{highest['amount']:,.2f}")
    c1.write(f"📝 {highest['description']}")
    c2.metric("📊 Average Expense", f"₹{avg:,.2f}")
    c3.metric("🏷️ Highest Category", max(cats, key=cats.get))
else:
    st.info(f"No expenses found for {selected_month} {selected_year}.")

# Budget
st.subheader("💰 Monthly Budget")
budget_key = f"{selected_year}-{month_num}"
old_budget = st.session_state.budgets.get(budget_key, 0.0)
budget = st.number_input("Set your monthly budget", min_value=0.0, step=500.0,
                         value=float(old_budget), format="%.2f", key=f"budget_{budget_key}")
if budget != old_budget:
    try:
        db.table("budgets").upsert({"user_id": uid, "year": selected_year,
            "month": month_num, "amount": float(budget)},
            on_conflict="user_id,year,month").execute()
        st.session_state.budgets[budget_key] = float(budget)
        st.success("Budget saved.")
    except Exception as exc:
        st.error(f"Could not save budget: {exc}")

# Savings goal
st.divider()
st.subheader("🎯 Savings Goal")
old_goal = float(st.session_state.savings_goal)
goal = st.number_input("Set your savings goal", min_value=0.0, step=500.0,
                       value=old_goal, format="%.2f", key="savings_goal_input")
if goal != old_goal:
    try:
        db.table("savings_goals").upsert({"user_id": uid, "goal": float(goal)},
                                         on_conflict="user_id").execute()
        st.session_state.savings_goal = float(goal)
        st.success("Savings goal updated!")
    except Exception as exc:
        st.error(f"Could not save savings goal: {exc}")
if goal > 0:
    remaining = budget - month_total
    st.write(f"🎯 Your savings goal is ₹{goal:,.2f}")
    st.progress(max(0.0, min(remaining / goal, 1.0)))
    st.write(f"💵 Remaining from this month's budget: ₹{remaining:,.2f}")
    if remaining >= goal:
        st.success("The amount remaining from your budget meets your goal.")
    elif remaining > 0:
        st.info(f"₹{goal - remaining:,.2f} more would need to remain to meet this goal.")
    else:
        st.warning("Spending has reached or exceeded the monthly budget. This is budget progress, not actual savings.")

# Search and filters
st.divider()
st.subheader("Your Expenses")
f1, f2 = st.columns(2)
search = f1.text_input("🔍 Search expenses", placeholder="Search by description...")
cat_filter = f1.selectbox("📂 Filter by category", ["All"] + CATEGORIES)
method_filter = f2.selectbox("💳 Filter by payment method", ["All"] + PAYMENT_METHODS)
filtered = [x for x in expenses if x["date"].year == selected_year
            and x["date"].month == month_num
            and search.casefold() in x["description"].casefold()
            and (cat_filter == "All" or x["category"] == cat_filter)
            and (method_filter == "All" or x["payment_method"] == method_filter)]
if not expenses:
    st.info("No expenses added yet.")
elif not filtered:
    st.info("No expenses match the selected month and filters.")
for x in filtered:
    item_col, action_col = st.columns([4, 1])
    item_col.markdown(f"### 💰 ₹{x['amount']:,.2f}")
    item_col.write(f"📅 {x['date']} • 📝 {x['description']} • 🏷️ {x['category']} • 💳 {x['payment_method']}")
    edit_col, delete_col = action_col.columns(2)
    if edit_col.button("✏️", key=f"edit_{x['id']}"):
        st.session_state.editing = x["id"]
        st.rerun()
    if delete_col.button("🗑️", key=f"delete_{x['id']}"):
        try:
            db.table("expenses").delete().eq("id", x["id"]).eq("user_id", uid).execute()
            st.session_state.editing = None
            st.rerun()
        except Exception as exc:
            st.error(f"Could not delete expense: {exc}")

# Edit selected expense
edit_id = st.session_state.editing
edit_item = next((x for x in expenses if x["id"] == edit_id), None)
if edit_item:
    st.divider()
    st.subheader("✏️ Edit Expense")
    with st.form(f"edit_{edit_id}"):
        new_amount = st.number_input("Amount (₹)", min_value=0.01, value=float(edit_item["amount"]), step=10.0)
        new_description = st.text_input("Description", value=edit_item["description"])
        new_category = st.selectbox("Category", CATEGORIES,
            index=CATEGORIES.index(edit_item["category"]) if edit_item["category"] in CATEGORIES else 4)
        old_method = edit_item["payment_method"]
        new_method = st.selectbox("Payment Method", PAYMENT_METHODS,
            index=PAYMENT_METHODS.index(old_method) if old_method in PAYMENT_METHODS else 6)
        new_date = st.date_input("Date", value=edit_item["date"])
        save = st.form_submit_button("Save Changes", type="primary")
        cancel = st.form_submit_button("Cancel")
    if cancel:
        st.session_state.editing = None
        st.rerun()
    if save:
        if not new_description.strip():
            st.error("Description cannot be empty.")
        else:
            try:
                db.table("expenses").update({
                    "expense_date": new_date.isoformat(), "amount": float(new_amount),
                    "description": new_description.strip(), "category": new_category,
                    "payment_method": new_method
                }).eq("id", edit_id).eq("user_id", uid).execute()
                st.session_state.editing = None
                st.success("Expense updated.")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not update expense: {exc}")
elif edit_id is not None:
    st.session_state.editing = None

# Overview and budget status
st.divider()
st.subheader("💵 Expense Overview")
o1, o2, o3 = st.columns(3)
o1.metric("Total Spent (All Time)", f"₹{total:,.2f}")
o2.metric("Selected Month", f"₹{month_total:,.2f}")
o3.metric("Number of Expenses", len(expenses))
st.subheader("💰 Budget Status")
remaining_budget = budget - month_total
if budget > 0:
    used = month_total / budget
    st.progress(min(used, 1.0))
    st.write(f"{used * 100:.1f}% of your budget used")
if remaining_budget >= 0:
    st.success(f"🟢 You have ₹{remaining_budget:,.2f} remaining this month.")
else:
    st.error(f"🔴 You have exceeded your budget by ₹{abs(remaining_budget):,.2f}.")

# Category and payment summaries
st.divider()
st.subheader("📊 Category Summary")
category_totals = {}
for x in expenses:
    category_totals[x["category"]] = category_totals.get(x["category"], 0) + x["amount"]
if category_totals:
    for name, value in category_totals.items():
        st.write(f"**{name}:** ₹{value:,.2f}")
    st.bar_chart(category_totals)
else:
    st.info("No category data available yet.")

st.divider()
st.subheader(f"📅 {selected_month} {selected_year} Category Summary")
monthly_cats = {}
for x in selected:
    monthly_cats[x["category"]] = monthly_cats.get(x["category"], 0) + x["amount"]
if monthly_cats:
    for name, value in monthly_cats.items():
        st.write(f"**{name}:** ₹{value:,.2f}")
    st.bar_chart(monthly_cats)
else:
    st.info(f"No expenses found for {selected_month} {selected_year}.")

st.divider()
st.subheader("💳 Payment Method Summary")
payment_totals = {}
for x in selected:
    payment_totals[x["payment_method"]] = payment_totals.get(x["payment_method"], 0) + x["amount"]
if payment_totals:
    for name, value in payment_totals.items():
        st.write(f"**{name}:** ₹{value:,.2f}")
    st.bar_chart(payment_totals)
else:
    st.info("No payment data available for this month.")

# Spending trends
st.divider()
st.subheader("📈 Spending Trends")
year_expenses = [x for x in expenses if x["date"].year == selected_year]
monthly_totals = {name: 0.0 for name in MONTHS}
for x in year_expenses:
    monthly_totals[x["date"].strftime("%B")] += x["amount"]
monthly_data = pd.DataFrame({"Month": MONTHS, "Amount": [monthly_totals[m] for m in MONTHS]})
if monthly_data["Amount"].sum() > 0:
    chart = alt.Chart(monthly_data).mark_bar().encode(
        x=alt.X("Month:N", sort=MONTHS, title="Month"),
        y=alt.Y("Amount:Q", title="Amount (₹)"),
        tooltip=[alt.Tooltip("Month:N"), alt.Tooltip("Amount:Q", format=",.2f")]
    )
    st.altair_chart(chart, use_container_width=True)
else:
    st.info(f"No spending trend data available for {selected_year}.")
if month_num > 1:
    previous = MONTHS[month_num - 2]
    difference = monthly_totals[selected_month] - monthly_totals[previous]
    if difference > 0:
        st.warning(f"📈 You spent ₹{difference:,.2f} more than {previous} in {selected_year}.")
    elif difference < 0:
        st.success(f"📉 You spent ₹{abs(difference):,.2f} less than {previous} in {selected_year}.")
    else:
        st.info(f"➡️ Your spending is the same as {previous} in {selected_year}.")
else:
    st.info("January has no previous month within the selected year to compare.")

# CSV export
st.divider()
st.subheader("📥 Export Expenses")
st.caption("Download your filtered expenses as a CSV file.")
st.download_button("📥 Download Filtered Expenses", csv_text(filtered),
                   file_name=f"expenses_{selected_year}_{month_num:02d}.csv", mime="text/csv")
st.write(f"**{len(filtered)} expense(s) ready to download.**")

# Clear this account's expenses only
st.divider()
st.subheader("⚠️ Manage Data")
if "confirm_clear" not in st.session_state:
    st.session_state.confirm_clear = False
if st.button("Clear All Expenses", type="secondary"):
    st.session_state.confirm_clear = True
if st.session_state.confirm_clear:
    st.warning("This permanently deletes all expenses in your account. Budgets and savings goal stay unchanged.")
    yes, no = st.columns(2)
    if yes.button("Yes, clear all my expenses", type="primary"):
        try:
            db.table("expenses").delete().eq("user_id", uid).execute()
            st.session_state.expenses = []
            st.session_state.editing = None
            st.session_state.confirm_clear = False
            st.rerun()
        except Exception as exc:
            st.error(f"Could not clear expenses: {exc}")
    if no.button("Cancel"):
        st.session_state.confirm_clear = False
        st.rerun()

st.divider()
st.caption("💰 Personal Expense Tracker • Created by Piyush Dhanraj")
