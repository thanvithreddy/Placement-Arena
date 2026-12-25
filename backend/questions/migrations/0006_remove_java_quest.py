from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('questions', '0005_alter_question_category'),
    ]

    operations = [
        migrations.DeleteModel(name='UserJavaProgress'),
        migrations.DeleteModel(name='UserGamificationProfile'),
        migrations.DeleteModel(name='JavaTopic'),
    ]
