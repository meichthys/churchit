frappe.provide("frappe.dashboards.chart_sources");

frappe.dashboards.chart_sources["Fund Goal Progress"] = {
	method: "churchit.cit_finances.dashboard_chart_source.fund_goal_progress.fund_goal_progress.get",
};
