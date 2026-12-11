from unittest import TestCase

from gps_time_pi.pps_history import History


def chain(pulse, gnss="OK", mode="GPS_PPS", source="SELECTED"):
    return {"pps": {"pulse_health": pulse}, "gnss": {"nav_time_solution": gnss},
            "status": {"code": mode}, "chrony": {"pps_status": source}}


class TestHistory(TestCase):
    def test_counts_only_observed_time_and_tracks_recorded_outages(self):
        history = History()
        for epoch, sample in ((100, chain("HEALTHY")), (101, chain("LOST", mode="HOLDOVER")),
                              (102, chain("LOST", "FAILED", "NETWORK_FAILOVER")),
                              (103, chain("HEALTHY")), (120, chain("HEALTHY")),
                              (121, chain("HEALTHY"))):
            history.observe(epoch, sample)
        result = history.view([{"start_epoch": 101, "duration_s": 2}])
        self.assertEqual(result["observed_s"], 4)
        self.assertEqual(result["unavailable_s"], 2)
        self.assertEqual(result["availability_pct"], 50)
        self.assertEqual(result["current_uptime_s"], 1)
        self.assertEqual(result["outages_24h"], 1)
        self.assertEqual(result["last_outage_s"], 2)
        self.assertEqual([row["state"] for row in result["timeline"]],
                         ["gnss_pps_healthy", "unknown", "network_failover", "holdover", "gnss_pps_healthy"])

    def test_classifies_physical_loss_separately_from_source_not_selected(self):
        history = History()
        history.observe(100, chain("HEALTHY", mode="DEGRADED", source="ACCEPTED"))
        history.observe(101, chain("LOST", mode="DEGRADED"))
        history.observe(102, chain("LOST", "FAILED", "DEGRADED"))
        history.observe(103, chain("LOST", "FAILED", "DEGRADED"))
        self.assertEqual([row["state"] for row in history.view([])["timeline"]],
                         ["gnss_pps_failed", "gnss_healthy_pps_failed", "pps_not_selected"])
