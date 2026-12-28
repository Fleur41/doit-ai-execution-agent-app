package com.fleur41.doit.data

enum class TaskKind { Call, Mail, Shop, Money, Learn, Write, Sport, Health, Home, Food, Travel, People, Code, Gift, Link, Other }

/** The first word that is known decides. The website has the same words, in lib/task-kind.ts. */
private val WORDS = mapOf(
    TaskKind.Call to "call phone ring",
    TaskKind.Mail to "email emails mail reply send",
    TaskKind.Shop to "buy shop shopping groceries order",
    TaskKind.Money to "pay rent invoice invoices bill bills tax taxes bank budget finance",
    TaskKind.Learn to "learn read study course exam practise practice revise",
    TaskKind.Write to "write draft report cv resume essay blog edit notes presentation slides",
    TaskKind.Sport to "gym run workout yoga walk exercise swim",
    TaskKind.Health to "doctor dentist medicine pills health appointment",
    TaskKind.Home to "clean laundry wash kitchen home garden repair",
    TaskKind.Food to "cook dinner lunch breakfast recipe bake",
    TaskKind.Travel to "travel flight flights trip hotel pack train passport visa",
    TaskKind.People to "meet meeting interview talk team",
    TaskKind.Code to "code bug deploy website app software test",
    TaskKind.Gift to "birthday gift present party",
).flatMap { (kind, words) -> words.split(' ').map { it to kind } }.toMap()

val Task.kind: TaskKind
    get() = "$title $category".lowercase().split(Regex("[^\\p{L}]+")).firstNotNullOfOrNull(WORDS::get) ?: if (link != null) TaskKind.Link else TaskKind.Other
