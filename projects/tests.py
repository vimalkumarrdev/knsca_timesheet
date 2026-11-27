from django.test import TestCase

from .forms import ProjectForm
from .models import Client, Project


class ProjectFormValidationTests(TestCase):
    def setUp(self):
        self.client_one = Client.objects.create(name="Client One")
        self.client_two = Client.objects.create(name="Client Two")
        Project.objects.create(name="Shared Project", client=self.client_one)

    def test_project_name_must_be_unique_within_selected_client(self):
        form = ProjectForm(
            data={
                "name": "Shared Project",
                "client": self.client_one.pk,
                "status": Project.Status.IN_PROGRESS,
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("name", form.errors, form.errors)
        self.assertEqual(
            form.errors["name"],
            ["A project with this name already exists for this client."],
        )

    def test_project_name_can_be_reused_for_another_client(self):
        form = ProjectForm(
            data={
                "name": "Shared Project",
                "client": self.client_two.pk,
                "status": Project.Status.IN_PROGRESS,
            }
        )

        self.assertTrue(form.is_valid(), form.errors)

    def test_project_can_keep_its_name_when_edited(self):
        project = Project.objects.get(client=self.client_one)
        form = ProjectForm(
            data={
                "name": project.name,
                "client": self.client_one.pk,
                "status": project.status,
            },
            instance=project,
        )

        self.assertTrue(form.is_valid(), form.errors)
