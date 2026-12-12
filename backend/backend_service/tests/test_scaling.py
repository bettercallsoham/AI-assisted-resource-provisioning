"""Policy edge cases. These fixtures are synthetic test cases, not experiment results."""
import unittest
from ..scaling import recommend


class ResourcePolicyTests(unittest.TestCase):
    def setUp(self):
        self.r=dict(available=True,cpu_limit_cores=.75,cpu_utilization=.95,cpu_throttled_fraction=.8,
                    memory_utilization=.1,memory_working_mib=25.6,memory_limit_mib=256,
                    memory_pressure_events=0,network_rx_mbps=.1,network_tx_mbps=.2,network_errors=0)
        self.profiles={'profiles':[dict(cpu_limit_cores=1.5,passed=True,validated_rps=26)]}

    def test_cpu_upgrade_uses_a_sufficient_measured_configuration(self):
        plan=recommend(18,12,self.r,.04,self.profiles)
        self.assertEqual(plan['primary'],'cpu');self.assertEqual(plan['actions'][0]['target'],1.5)
        self.assertEqual(plan['actions'][0]['validated_rps'],26)
        self.assertFalse(plan['actions'][1]['scale']);self.assertFalse(plan['actions'][2]['scale'])

    def test_unknown_telemetry_cannot_diagnose_cpu(self):
        self.assertEqual(recommend(20,12,{'available':False},None)['primary'],'unknown')

    def test_healthy_cpu_does_not_get_blamed_for_unexplained_overload(self):
        self.r.update(cpu_utilization=.2,cpu_throttled_fraction=0)
        self.assertEqual(recommend(20,12,self.r,.04)['primary'],'unknown')

    def test_memory_pressure_is_resource_specific(self):
        self.r.update(memory_utilization=.92,memory_working_mib=235.52)
        plan=recommend(5,12,self.r,.04)
        self.assertEqual(plan['primary'],'memory');self.assertTrue(plan['actions'][1]['scale'])
        self.assertEqual(plan['actions'][1]['target'],384)

    def test_insufficient_profile_is_never_called_validated(self):
        plan=recommend(50,12,self.r,.04,self.profiles)
        self.assertIsNone(plan['actions'][0]['validated_rps'])
        self.assertIn('estimate',plan['actions'][0]['detail'])

    def test_same_workload_saturation_test_allows_proactive_cpu_recommendation(self):
        self.r.update(cpu_utilization=.05,cpu_throttled_fraction=0)
        self.profiles['profiles'].append(dict(cpu_limit_cores=.75,passed=False,validated_rps=None,mean_cpu_utilization=.98,mean_throttled_fraction=.8))
        self.assertEqual(recommend(18,12,self.r,.04,self.profiles)['primary'],'cpu')

    def test_real_enforced_network_pressure_selects_bandwidth(self):
        self.r.update(workload_kind='network',network_capacity_mbps=2,network_offered_mbps=6,
                      network_egress_utilization=.96,network_payload_mbps=1.92)
        plan=recommend(3,None,self.r,.04,self.profiles)
        self.assertEqual(plan['primary'],'network');self.assertEqual(plan['actions'][2]['target'],9)
        self.assertFalse(plan['actions'][0]['scale'])

    def test_network_errors_without_known_capacity_do_not_invent_bandwidth(self):
        self.r.update(network_errors=3,workload_kind='network')
        action=recommend(3,None,self.r,None)['actions'][2]
        self.assertIsNone(action['target']);self.assertFalse(action['scale'])


if __name__=='__main__':unittest.main()
