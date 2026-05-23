import os
import json
import config
from workflow import ClosiraWorkflow
from models import ConversationState

def run_simulation(scenario_name, messages_list):
    """Run a simulated conversation sequence and return a detailed markdown log."""
    workflow = ClosiraWorkflow()
    
    log = []
    log.append(f"# Conversation Transcript: {scenario_name}\n")
    log.append(f"**Clinic:** Bloom Aesthetics Clinic")
    log.append(f"**Target Behavior:** {scenario_name}\n")
    log.append("---")
    log.append("## Chat History\n")
    
    for i, user_msg in enumerate(messages_list, 1):
        log.append(f"### Turn {i}")
        log.append(f"**Customer:** \"{user_msg}\"")
        
        # Process message
        response = workflow.process_message(user_msg)
        
        log.append(f"**Assistant:** \"{response}\"")
        log.append("\n**System State Metadata:**")
        log.append(f"- **State:** `{workflow.state.value}`")
        log.append(f"- **Unanswered Questions Count:** `{workflow.unanswered_questions_count}`")
        
        # Log lead details
        lead_dict = {
            "treatment_interest": workflow.lead_data.treatment_interest,
            "previous_treatments": workflow.lead_data.previous_treatments,
            "skin_goals": workflow.lead_data.skin_goals
        }
        log.append(f"- **Lead Details Extracted:** `{json.dumps(lead_dict)}`")
        
        # Log escalation details
        if workflow.state == ConversationState.ESCALATED:
            log.append(f"- **Escalation Reason:** *\"{workflow.escalation_reason}\"*")
            log.append(f"- **Trigger Type:** `{workflow.escalation_trigger_type.value}`")
            
        log.append("")
        
        # If conversation hits end state, stop simulation
        if workflow.state in [ConversationState.ESCALATED, ConversationState.COMPLETED]:
            log.append("*(System reached an terminal state; ending active dialog simulation)*\n")
            break
            
    # Generate and append Session Summary
    log.append("---")
    log.append("## Post-Session Automated Operations Report (Stage 4 Summary)")
    summary = workflow.generate_session_summary()
    
    log.append(f"\n- **Identified Customer Intent:** {summary.customer_intent}")
    log.append("- **Collected Lead Data:**")
    for k, v in summary.details_collected.items():
        log.append(f"  - *{k.replace('_', ' ').title()}:* {v}")
        
    log.append("- **SOP Gaps Identified:**")
    if summary.sop_gaps:
        for gap in summary.sop_gaps:
            log.append(f"  - \"{gap}\"")
    else:
        log.append("  - *None (All user questions were answered directly from SOP guidelines)*")
        
    log.append(f"- **Recommended Next Action:** **{summary.recommended_next_action}**\n")
    
    return "\n".join(log)

def main():
    print("[Test Harness] Creating output folder 'test_transcripts'...")
    os.makedirs("test_transcripts", exist_ok=True)
    
    # 1. In-SOP Question Simulation
    print("[Test Harness] Simulating Test 1: In-SOP Questions...")
    t1_inputs = [
        "Hello! I am thinking about getting botox. What are your Botox prices, and what are your opening hours?"
    ]
    t1_md = run_simulation("In-SOP FAQ Answering", t1_inputs)
    with open("test_transcripts/1_in_sop_question.md", "w", encoding="utf-8") as f:
        f.write(t1_md)
        
    # 2. Out-of-Scope Question Simulation (Triggers Escalation on > 2 unanswered)
    print("[Test Harness] Simulating Test 2: Out-of-Scope Escalation...")
    t2_inputs = [
        "Hi there, do you guys allow dogs inside the clinic? I want to bring my golden retriever.",
        "Oh, that's okay. What brand of fillers do you guys use for treatment?",
        "Right, and how long does a standard botox session take?"
    ]
    t2_md = run_simulation("Out-of-Scope Accumulation Handoff (> 2 Gaps)", t2_inputs)
    with open("test_transcripts/2_out_of_scope_question.md", "w", encoding="utf-8") as f:
        f.write(t2_md)
        
    # 3. Frustration / Anger Complaint Escalation Simulation
    print("[Test Harness] Simulating Test 3: Complaint Sentiment Escalation...")
    t3_inputs = [
        "I want to make a formal complaint right now! My Botox injection last week left severe bruising, and you guys cancelled my follow-up appointment today at the last minute! I am extremely angry about this terrible service!"
    ]
    t3_md = run_simulation("Frustrated Complaint Sentiment Handoff", t3_inputs)
    with open("test_transcripts/3_escalation_trigger.md", "w", encoding="utf-8") as f:
        f.write(t3_md)
        
    # 4. Lead Qualification Simulation (Complete flow)
    print("[Test Harness] Simulating Test 4: Structured B2C Lead Qualification...")
    t4_inputs = [
        "Hi, I'm looking to book a cosmetic appointment at your clinic.",
        "I'd like to get Botox, please.",
        "No, I haven't had any cosmetic injections before. This would be my first time.",
        "My main goals are smoothing out forehead lines and getting a refreshed, anti-aging look."
    ]
    t4_md = run_simulation("Structured Customer Lead Qualification", t4_inputs)
    with open("test_transcripts/4_lead_qualification.md", "w", encoding="utf-8") as f:
        f.write(t4_md)
        
    # 5. Session Summary Simulation (Partial Lead Qual then Medical Question Escalation)
    print("[Test Harness] Simulating Test 5: Full Conversation End-to-End Summary...")
    t5_inputs = [
        "Hello, I would like to book a free consultation please.",
        "Yes, I want a free consultation, and I've had Botox once last year.",
        "But wait, I am currently pregnant. Is Botox safe to get during pregnancy?"
    ]
    t5_md = run_simulation("Conversation End-to-End Summary & Gap Analysis", t5_inputs)
    with open("test_transcripts/5_conversation_summary.md", "w", encoding="utf-8") as f:
        f.write(t5_md)
        
    print("[Test Harness] All 5 simulations executed successfully. Transcripts written to 'test_transcripts/'.")

if __name__ == "__main__":
    main()
