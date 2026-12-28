import unittest


class TestPipelineFailure(unittest.TestCase):

    def test_intentional_failure(self):
        self.fail("Intentional failure to validate CI quality gates")


if __name__ == "__main__":
    unittest.main()