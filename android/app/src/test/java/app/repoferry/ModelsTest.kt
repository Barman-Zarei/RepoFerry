package app.repoferry

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ModelsTest {
    @Test fun emptySelectionIsInvalid() = assertTrue(validateOptions(emptySet()).isNotEmpty())
    @Test fun branchesNeedHistory() = assertTrue(validateOptions(setOf("branches")).isNotEmpty())
    @Test fun commentsNeedIssues() = assertTrue(validateOptions(setOf("issue_comments")).isNotEmpty())
    @Test fun recommendedIsValid() = assertEquals(emptyList<String>(), validateOptions(RECOMMENDED))
    @Test fun allowExistingIsNotUnknown() = assertEquals(emptyList<String>(), validateOptions(setOf("git_history", "issues", "allow_existing")))
    @Test fun unsupportedResourcesAreMarked() =
        assertEquals(setOf("reviews", "discussions", "discussion_comments"), RESOURCES.filter { it.support == Support.UNSUPPORTED }.map { it.key }.toSet())
}
