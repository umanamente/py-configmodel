import os
import unittest
from unittest.mock import patch

from mock_Serializer import MockSerializer, mock_return_path_as_value

from configmodel import ConfigModel, config_file, nested_field
from configmodel.errors import ConfigSchemaError
from configmodel.FieldBase import FieldBase

__author__ = "Vasily Maslyukov"
__license__ = "MIT"

TEST_CONFIG_FILE = "config.mock"
ANOTHER_CONFIG_FILE = "second_config.mock"


class TestConfigModel(unittest.TestCase):

    def setUp(self):
        super().setUp()
        registry = MockSerializer.registration()
        registry.start()
        self.addCleanup(registry.stop)

    def test_forbid_instances_of_static_config(self):
        """
        If @config_file decorator is used, ConfigModel should not be instantiated
        """
        @config_file(TEST_CONFIG_FILE)
        class StaticConfig(ConfigModel):
            product_key = "1234567890"

        with self.assertRaises(ConfigSchemaError):
            StaticConfig()

    def test_allow_instances_of_non_static_config(self):
        """
        If @config_file decorator is not used, ConfigModel could be instantiated
        """
        class NonStaticConfig(ConfigModel):
            value1 = "default value"

        instance = NonStaticConfig(TEST_CONFIG_FILE)
        self.assertEqual("default value", instance.value1)

    def test_create_instances(self):
        """
        Create two instances of the same class.
        Check that they are different objects, and don't share values
        """
        class ConfigInstance(ConfigModel):
            value1 = "1001"
            value2 = "1002"

            class NestedConfig(ConfigModel):
                color = "2003"
                saturation = "2004"

            purple_config = NestedConfig()
            red_config = NestedConfig()

        # create two instances
        instance1 = ConfigInstance(TEST_CONFIG_FILE)
        instance2 = ConfigInstance(ANOTHER_CONFIG_FILE)

        # set different values
        instance1.purple_config.color = "orange"
        instance2.purple_config.color = "green"

        # check how many fields are defined in total (including nested)
        all_fields = instance1._get_all_fields_recursive()
        self.assertEqual(6, len(all_fields))

        # if a decorator is not used, classes should not act as singletons
        self.assertIsNone(instance1.NestedConfig._get_instance())
        self.assertIsNone(instance2.NestedConfig._get_instance())

        # check that instances are different
        self.assertIsNot(instance1._fields, instance2._fields)
        self.assertIsNot(instance1.purple_config, instance2.purple_config)

        self.assertNotEqual(instance1.purple_config.color, instance2.purple_config.color)

        # check that static variables are not changed (only instance variables shall be changed)
        self.assertEqual("2003", ConfigInstance.purple_config.color)

    def test_nested_instance_of_outer_class(self):
        """
        Define a nested class outside the main class.
        Check that it's possible to create an instance of the nested class.
        """
        class OuterNestedConfig(ConfigModel):
            value1 = "1001"
            value2 = "1002"

        class MainConfig(ConfigModel):
            value1 = "2001"
            value2 = "2002"
            outer_nested_config = OuterNestedConfig()

        instance1 = MainConfig(TEST_CONFIG_FILE)
        instance2 = MainConfig(ANOTHER_CONFIG_FILE)
        self.assertEqual(instance1.outer_nested_config.value1, "1001")

        # assign different values
        instance1.outer_nested_config.value1 = "red value"
        instance2.outer_nested_config.value1 = "green value"

        # check that instances are different
        self.assertIsNot(instance1.outer_nested_config, instance2.outer_nested_config)
        self.assertNotEqual(instance1.outer_nested_config.value1, instance2.outer_nested_config.value1)
        self.assertEqual("red value", instance1.outer_nested_config.value1)
        self.assertEqual("green value", instance2.outer_nested_config.value1)
        # check that static variables are not changed (only instance variables shall be changed)
        self.assertEqual("1001", MainConfig.outer_nested_config.value1)

    def test_forbid_both_nested_class_decorator_and_instance(self):
        """
        If nested class is decorated with @nested_field, it's not allowed to define an instance of the same class.
        """
        with self.assertRaises(ConfigSchemaError):
            @config_file(TEST_CONFIG_FILE)
            class RootConfig(ConfigModel):
                # use decorator
                @nested_field("nested_config")
                class NestedConfig(ConfigModel):
                    pass
                # also define instance (not allowed with decorator)
                other_instance = NestedConfig()

    def test_initialize_fields_decorated(self):
        """
        Check that fields are initialized correctly when using @nested_field decorator
        """
        # define config
        @config_file(TEST_CONFIG_FILE)
        class StaticConfig(ConfigModel):
            product_key = "1234567890"

            @nested_field("magenta_config")
            class NestedConfig(ConfigModel):
                parameter1 = "default value"

        # an instance of StaticConfig should be created because it's decorated
        root_instance = StaticConfig._get_instance()
        self.assertIsNotNone(root_instance)

        all_fields = root_instance._get_all_fields_recursive()
        self.assertEqual(2, len(all_fields))

        # check paths
        with patch.object(MockSerializer, "get_value", side_effect=mock_return_path_as_value) as mock_get_value:
            self.assertEqual("product_key", StaticConfig.product_key)
            mock_get_value.assert_called_with(["product_key"])
            # accessing field using static class, but serializer should receive @nested_field path
            self.assertEqual("magenta_config.parameter1", StaticConfig.NestedConfig.parameter1)
            mock_get_value.assert_called_with(["magenta_config", "parameter1"])

    def test_initialize_fields_empty_values(self):
        """
        Check that fields are initialized correctly when default values are not specified
        """
        # define config
        @config_file(TEST_CONFIG_FILE)
        class StaticConfig(ConfigModel):
            product_key: str

            @nested_field("purple_config")
            class NestedConfig(ConfigModel):
                parameter1: str
                parameter2: int
                parameter3: str = "default value"

        # an instance of StaticConfig should be created because it's decorated
        root_instance = StaticConfig._get_instance()
        self.assertIsNotNone(root_instance)

        all_fields = root_instance._get_all_fields_recursive()
        self.assertEqual(4, len(all_fields))

        # check paths
        with patch.object(MockSerializer, "get_value", side_effect=mock_return_path_as_value) as mock_get_value:
            # accessing field using static class, but serializer should receive @nested_field path
            self.assertEqual("purple_config.parameter1", StaticConfig.NestedConfig.parameter1)
            mock_get_value.assert_called_with(["purple_config", "parameter1"])
            self.assertEqual("purple_config.parameter2", StaticConfig.NestedConfig.parameter2)
            mock_get_value.assert_called_with(["purple_config", "parameter2"])

    def test_paths(self):
        """
        Test complex config with multiple levels of nesting
        """
        # define config
        @config_file(TEST_CONFIG_FILE)
        class StaticConfig(ConfigModel):
            string_value = "1234567890"
            integer_value = 1234567890
            float_value = 1234567890.0
            boolean_value_true = True
            boolean_value_false = False

            class ApiKey(ConfigModel):
                client_id = "8298"
                secret = "98297821"

            class MultilevelConfig(ConfigModel):
                root_parameter = "root value"
                other_parameter = "other value"

                class RedConfig(ConfigModel):
                    red_parameter = "red value"
                    pink_parameter = "pink value"

                @nested_field("green_config")
                class RenamedConfig(ConfigModel):
                    green_parameter = "green value"
                    grass_price = 17

        # test get_value
        with patch.object(MockSerializer, "get_value", side_effect=mock_return_path_as_value) as mock_get_value:
            self.assertEqual("string_value", StaticConfig.string_value)
            mock_get_value.assert_called_with(["string_value"])
            self.assertEqual("api_key.client_id", StaticConfig.ApiKey.client_id)
            mock_get_value.assert_called_with(["api_key", "client_id"])
            self.assertEqual(
                "multilevel_config.red_config.red_parameter",
                StaticConfig.MultilevelConfig.RedConfig.red_parameter,
            )
            mock_get_value.assert_called_with(["multilevel_config", "red_config", "red_parameter"])
            self.assertEqual(
                "multilevel_config.green_config.green_parameter",
                StaticConfig.MultilevelConfig.RenamedConfig.green_parameter,
            )
            mock_get_value.assert_called_with(["multilevel_config", "green_config", "green_parameter"])

        # test set_value
        with patch.object(MockSerializer, "set_value") as mock_set_value:
            StaticConfig.string_value = "new value"
            mock_set_value.assert_called_with(["string_value"], "new value")
            StaticConfig.ApiKey.client_id = "new client id"
            mock_set_value.assert_called_with(["api_key", "client_id"], "new client id")
            StaticConfig.MultilevelConfig.RedConfig.red_parameter = "new red value"
            mock_set_value.assert_called_with(["multilevel_config", "red_config", "red_parameter"], "new red value")
            StaticConfig.MultilevelConfig.RenamedConfig.green_parameter = "new green value"
            mock_set_value.assert_called_with(["multilevel_config", "green_config", "green_parameter"], "new green value")

    def test_nested_classes_are_added_to_fields(self):
        """
        Check that nested classes are added to fields
        """
        @config_file(TEST_CONFIG_FILE)
        class StaticConfig(ConfigModel):
            string_value = "1234567890"

            class NestedConfig(ConfigModel):
                parameter1 = "default value"

        # an instance of StaticConfig should be created because it's decorated
        root_instance = StaticConfig._get_instance()
        self.assertIsNotNone(root_instance)

        root_fields = root_instance._fields
        self.assertIn("NestedConfig", root_fields)

    def test_unsupported_fields(self):
        """
        Check that unsupported fields are not allowed
        """
        cases = (
            {"key1": "value1", "key2": "value2"},
            ["value1", "value2"],
            {"value1", "value2"},
        )
        for value in cases:
            with self.assertRaisesRegex(ConfigSchemaError, "unsupported_field"):
                @config_file(TEST_CONFIG_FILE)
                class Unsupported(ConfigModel):
                    unsupported_field = value

    def test_uninitialized_fields(self):
        """
        Check that accessing uninitialized fields doesn't raise an exception
        """
        class UninitializedConfig(ConfigModel):
            parameter1 = "1234"

            class NestedConfig(ConfigModel):
                parameter2 = "5678"

        # ConfigModel is not initialized yet
        # assign to uninitialized fields
        UninitializedConfig.parameter1 = "7777"
        UninitializedConfig.NestedConfig.parameter2 = "8888"
        self.assertEqual("7777", UninitializedConfig.parameter1)
        self.assertEqual("8888", UninitializedConfig.NestedConfig.parameter2)

    def test_access_undefined_properties_1(self):
        """
        Check that accessing undefined properties doesn't raise an exception
        """
        @config_file(TEST_CONFIG_FILE)
        class UndefinedConfig(ConfigModel):
            parameter1 = "1234"

            class NestedConfig(ConfigModel):
                parameter2 = "5678"

        UndefinedConfig.NestedConfig.undefined_property = "new value"
        self.assertEqual("new value", UndefinedConfig.NestedConfig.undefined_property)

    def test_access_undefined_properties_2(self):
        """
        Check that accessing undefined properties doesn't raise an exception
        """
        # config is not initialized yet
        class UndefinedConfig(ConfigModel):
            parameter1 = "1234"

            @nested_field("nested_instance")
            class NestedConfig(ConfigModel):
                parameter2 = "5678"

        UndefinedConfig.NestedConfig.undefined_property = "new value"
        self.assertEqual("new value", UndefinedConfig.NestedConfig.undefined_property)

    def test_filename_not_specified(self):
        """
        Check that a detached model can store settings in memory
        """
        class UndefinedConfig(ConfigModel):
            parameter1 = "1234"

        instance = UndefinedConfig()
        instance.parameter1 = "new value"
        val = instance.parameter1
        self.assertEqual("new value", val)

    def test_assign_to_nested_class(self):
        """
        Check that assigning to nested class raises an exception
        """
        @config_file(TEST_CONFIG_FILE)
        class UndefinedConfig(ConfigModel):
            parameter1 = "1234"

            class NestedConfig(ConfigModel):
                parameter2 = "5678"

        with self.assertRaises(AttributeError):
            UndefinedConfig.NestedConfig = "new value"

    def test_fields_base(self):
        """
        Check that fields are initialized correctly
        """
        @config_file(TEST_CONFIG_FILE)
        class RootConfig(ConfigModel):
            generic_value = FieldBase("renamed_generic_value", "111")

            class NestedConfig(ConfigModel):
                nested_value = FieldBase("renamed_nested_value", "222")

        # check that serializer receives correct paths
        with patch.object(MockSerializer, "get_value", side_effect=mock_return_path_as_value) as mock_get_value:
            self.assertEqual("renamed_generic_value", RootConfig.generic_value)
            mock_get_value.assert_called_with(["renamed_generic_value"])
            self.assertEqual(
                "nested_config.renamed_nested_value", RootConfig.NestedConfig.nested_value
            )
            mock_get_value.assert_called_with(["nested_config", "renamed_nested_value"])

    def test_decorator_filename_same_directory(self):
        """
        Check that @config_file decorator creates a file in the same directory as the script
        """
        @config_file(TEST_CONFIG_FILE)
        class StaticConfig(ConfigModel):
            product_key = "1234"
            secret = "abcd"

        # check that file was created in the same directory as the script
        config_filename = StaticConfig._get_instance()._serializer.filename
        script_dir = os.path.dirname(os.path.realpath(__file__))
        expected_file_path = os.path.join(script_dir, TEST_CONFIG_FILE)

        self.assertEqual(expected_file_path, config_filename, "Config file was not created in the same directory as the script")

    def test_relative_filename_resolves_outside_working_directory(self):
        module_dir = os.path.join(os.getcwd(), "other-module")
        with patch("configmodel.Decorators.inspect") as source:
            source.getfile.return_value = os.path.join(module_dir, "settings.py")

            @config_file(TEST_CONFIG_FILE)
            class StaticConfig(ConfigModel):
                setting = "default"

        self.assertEqual(
            os.path.join(module_dir, TEST_CONFIG_FILE),
            StaticConfig._get_instance()._serializer.filename,
        )


if __name__ == '__main__':
    unittest.main()

